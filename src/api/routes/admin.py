"""Endpoints del panel admin — protegidos y sin `asignado_a`."""

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src import admin, sorteo as sorteo_mod, mailer, loader, config
from src.api.deps import get_db, get_current_admin

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_admin)],
)


# ── Lectura ──────────────────────────────────────────
@router.get("/stats")
def stats(con=Depends(get_db)):
    return admin.get_stats(con)


@router.get("/participants")
def participants(con=Depends(get_db)):
    return admin.list_participants_summary(con)


@router.get("/participants/{usuario}")
def participant_detail(usuario: str, con=Depends(get_db)):
    """
    Detalle completo de un participante desde `admin_participants_view`.
    Incluye todos sus datos declarados + estado de email + has_assignment.
    NO incluye `asignado_a` (la vista no lo expone).
    """
    p = admin.get_participant_detail(con, usuario)
    if not p:
        raise HTTPException(404, "Participante no encontrado")
    return p


@router.get("/integrity")
def integrity(con=Depends(get_db)):
    return admin.validate_sorteo_integrity(con)


# ── Sorteo ───────────────────────────────────────────
@router.post("/sorteo/run")
def run_sorteo(con=Depends(get_db)):
    try:
        result = sorteo_mod.ejecutar_sorteo(con)
        return {"ok": True, **result}
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/sorteo/reset")
def reset_sorteo(con=Depends(get_db)):
    n = sorteo_mod.reset_sorteo(con)
    return {"ok": True, "reseteados": n}


# ── Envío de emails ──────────────────────────────────
class SendEmailsRequest(BaseModel):
    mode: str                      # "all" | "pending" | "one"
    usuario: str | None = None
    dry_run: bool = False


@router.post("/emails/send")
def send_emails(body: SendEmailsRequest, con=Depends(get_db)):
    if not config.CSV_CREDENCIALES.exists():
        raise HTTPException(
            409,
            "No existe credenciales.csv. Regenera con data-processing.py "
            "(necesario porque contiene el PIN en claro para el email).",
        )

    if body.mode not in {"all", "pending", "one"}:
        raise HTTPException(400, "mode debe ser 'all', 'pending' o 'one'")

    if body.mode == "one" and not body.usuario:
        raise HTTPException(400, "usuario es requerido cuando mode='one'")

    df = pd.read_csv(config.CSV_CREDENCIALES, dtype=str).fillna("")

    if body.mode == "one":
        df = df[df["usuario"] == body.usuario]
        if df.empty:
            raise HTTPException(404, f"Usuario '{body.usuario}' no encontrado en credenciales")
    elif body.mode == "pending":
        pendientes = {
            r[0] for r in con.execute(
                "SELECT usuario FROM participantes WHERE email_sent_at IS NULL"
            ).fetchall()
        }
        df = df[df["usuario"].isin(pendientes)]

    if df.empty:
        return {"ok": True, "message": "Nada que enviar",
                "sent": 0, "failed": 0, "skipped": 0, "results": []}

    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not body.dry_run:
        raise HTTPException(400, "EMAIL_ENABLED=false en .env. Actívalo o usa dry_run=true.")

    results = mailer.send_all(
        smtp, df, dry_run=body.dry_run, app_url=config.get_app_url(),
    )

    if not body.dry_run:
        enviados = results.loc[results["status"] == "sent", "usuario"].tolist()
        if enviados:
            loader.mark_email_sent(con, enviados)

    # En dry-run, "dry_run" cuenta como "sent" (es lo que se habría enviado)
    ok_statuses = {"sent"} if not body.dry_run else {"sent", "dry_run"}
    sent_count = int(results["status"].isin(ok_statuses).sum())

    return {
        "ok": True,
        "dry_run": body.dry_run,
        "sent":    sent_count,
        "failed":  int((results["status"] == "failed").sum()),
        "skipped": int((results["status"] == "skipped").sum()),
        "results": results.to_dict(orient="records"),
    }


# ── Credenciales (para el botón "Copiar") ────────────
@router.get("/credentials/{usuario}")
def get_credentials(usuario: str):
    """
    Devuelve {usuario, nombre, codigo, pin} desde credenciales.csv.
    Solo funciona mientras el CSV exista (bórralo tras repartir).
    Requiere ALLOW_ADMIN_PREVIEW=true en .env.
    """
    if not config.env_bool("ALLOW_ADMIN_PREVIEW", default=False):
        raise HTTPException(
            403,
            "Copiar credenciales deshabilitado. Activa ALLOW_ADMIN_PREVIEW=true en .env.",
        )

    if not config.CSV_CREDENCIALES.exists():
        raise HTTPException(
            409,
            "No existe credenciales.csv (probablemente ya se borró tras repartir).",
        )

    df = pd.read_csv(config.CSV_CREDENCIALES, dtype=str).fillna("")
    row = df[df["usuario"] == usuario]
    if row.empty:
        raise HTTPException(404, f"Usuario '{usuario}' no está en credenciales.csv")

    r = row.iloc[0]
    return {
        "usuario": r["usuario"],
        "nombre":  r.get("nombre", ""),
        "codigo":  r["codigo"],
        "pin":     r["pin"],
    }