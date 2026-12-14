"""Endpoints del panel admin — protegidos y sin `asignado_a`."""

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src import admin, sorteo as sorteo_mod, mailer, loader, config
from src.api.deps import get_db, get_current_admin
from src.crypto import decrypt_pin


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


# ── Envío de emails (lee PINs desde la BD) ───────────
class SendEmailsRequest(BaseModel):
    mode: str                      # "all" | "pending" | "one"
    usuario: str | None = None
    dry_run: bool = False


@router.post("/emails/send")
def send_emails(body: SendEmailsRequest, con=Depends(get_db)):
    if body.mode not in {"all", "pending", "one"}:
        raise HTTPException(400, "mode debe ser 'all', 'pending' o 'one'")
    if body.mode == "one" and not body.usuario:
        raise HTTPException(400, "usuario es requerido cuando mode='one'")

    # 1. Leer de la BD según el modo
    with con.cursor() as cur:
        if body.mode == "pending":
            cur.execute("""
                SELECT usuario, nombre, email, codigo, pin_encrypted
                FROM participantes
                WHERE email_sent_at IS NULL
                ORDER BY usuario
            """)
        elif body.mode == "one":
            cur.execute("""
                SELECT usuario, nombre, email, codigo, pin_encrypted
                FROM participantes
                WHERE usuario = %s
            """, (body.usuario,))
        else:  # all
            cur.execute("""
                SELECT usuario, nombre, email, codigo, pin_encrypted
                FROM participantes
                ORDER BY usuario
            """)
        rows = cur.fetchall()

    if not rows:
        return {
            "ok": True, "message": "Nada que enviar",
            "sent": 0, "failed": 0, "skipped": 0, "results": [],
        }

    # 2. Construir DataFrame descifrando PINs
    data: list[dict] = []
    skipped: list[dict] = []
    for usuario, nombre, email, codigo, pin_enc in rows:
        if not pin_enc:
            skipped.append({
                "usuario": usuario, "email": email,
                "status": "skipped", "error": "PIN no disponible en BD",
            })
            continue
        try:
            pin = decrypt_pin(pin_enc)
        except Exception:
            skipped.append({
                "usuario": usuario, "email": email,
                "status": "skipped", "error": "No se pudo descifrar el PIN",
            })
            continue
        data.append({
            "usuario": usuario, "nombre": nombre,
            "email": email, "codigo": codigo, "pin": pin,
        })

    if not data:
        return {
            "ok": True,
            "message": "Nada que enviar (PINs no descifrables)",
            "sent": 0, "failed": 0, "skipped": len(skipped),
            "results": skipped,
        }

    df = pd.DataFrame(data)

    # 3. Verificar SMTP
    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not body.dry_run:
        raise HTTPException(400, "EMAIL_ENABLED=false en .env. Actívalo o usa dry_run=true.")

    # 4. Enviar
    results = mailer.send_all(
        smtp, df, dry_run=body.dry_run, app_url=config.get_app_url(),
    )

    # 5. Marcar email_sent_at
    if not body.dry_run:
        enviados = results.loc[results["status"] == "sent", "usuario"].tolist()
        if enviados:
            loader.mark_email_sent(con, enviados)

    # 6. Sumar skipped externos (los que no se enviaron por PIN)
    all_results = results.to_dict(orient="records") + skipped

    ok_statuses = {"sent"} if not body.dry_run else {"sent", "dry_run"}
    sent_count = int(results["status"].isin(ok_statuses).sum())

    return {
        "ok": True,
        "dry_run": body.dry_run,
        "sent": sent_count,
        "failed": int((results["status"] == "failed").sum()),
        "skipped": int((results["status"] == "skipped").sum()) + len(skipped),
        "results": all_results,
    }


# ── Credenciales (lee de BD, no del CSV) ─────────────
@router.get("/credentials/{usuario}")
def get_credentials(usuario: str, con=Depends(get_db)):
    if not config.env_bool("ALLOW_ADMIN_PREVIEW", default=False):
        raise HTTPException(403, "Deshabilitado. Activa ALLOW_ADMIN_PREVIEW=true.")

    with con.cursor() as cur:
        cur.execute(
            "SELECT nombre, codigo, pin_encrypted FROM participantes WHERE usuario = %s",
            (usuario,),
        )
        row = cur.fetchone()

    if not row:
        raise HTTPException(404, f"Usuario '{usuario}' no encontrado")

    nombre, codigo, pin_enc = row
    if not pin_enc:
        raise HTTPException(409, "PIN no disponible en BD (¿cargaste el CSV con --recreate?)")

    try:
        pin = decrypt_pin(pin_enc)
    except Exception:
        raise HTTPException(500, "No se pudo descifrar el PIN (¿PIN_ENCRYPTION_KEY cambió?)")

    return {
        "usuario": usuario,
        "nombre":  nombre,
        "codigo":  codigo,
        "pin":     pin,
    }