"""src/api/routes/admin.py"""

import subprocess
import sys
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from src import admin, sorteo as sorteo_mod, mailer, loader, config
from src.api.deps import get_db, get_current_admin

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_admin)],
)


# ── Stats / participantes ─────────────────────────────
@router.get("/stats")
def stats(con=Depends(get_db)):
    return admin.get_stats(con)


@router.get("/participants")
def participants(con=Depends(get_db)):
    return admin.list_participants_summary(con)


# ── Carga de participantes (rutas específicas ANTES de /{usuario}) ──
class ParticipantIn(BaseModel):
    usuario: str
    nombre: str
    email: str
    whatsapp: str | None = None
    steam_usuario: str | None = None
    steam_perfil: str | None = None
    steam_wishlist: str | None = None
    generos: str | None = None
    no_recibir: str | None = None
    ampliacion: str | None = None


class ParticipantsBulkIn(BaseModel):
    participantes: list[ParticipantIn]


@router.post("/participants/upload")
def upload_participants(payload: ParticipantsBulkIn, con=Depends(get_db)):
    rows = [p.model_dump() for p in payload.participantes]
    return admin.add_participants(con, rows)


@router.post("/participants/upload-csv")
async def upload_participants_csv(file: UploadFile = File(...), con=Depends(get_db)):
    content = (await file.read()).decode("utf-8")
    rows = admin.parse_csv(content)
    if not rows:
        raise HTTPException(400, "CSV vacío o sin encabezados válidos")
    return admin.add_participants(con, rows)


# ── Detalle individual (después de rutas específicas) ──
@router.get("/participants/{usuario}")
def participant_detail(usuario: str, con=Depends(get_db)):
    p = admin.get_participant_detail(con, usuario)
    if not p:
        raise HTTPException(404, "Participante no encontrado")
    return p


# ── Integridad ────────────────────────────────────────
@router.get("/integrity")
def integrity(con=Depends(get_db)):
    return admin.validate_sorteo_integrity(con)


# ── Sorteo ────────────────────────────────────────────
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


# ── Emails ────────────────────────────────────────────
class SendEmailsRequest(BaseModel):
    mode: str
    usuario: str | None = None
    dry_run: bool = False


@router.post("/emails/send")
def send_emails(body: SendEmailsRequest, con=Depends(get_db)):
    if not config.CSV_CREDENCIALES.exists():
        raise HTTPException(409, "No existe credenciales.csv.")
    if body.mode not in {"all", "pending", "one"}:
        raise HTTPException(400, "mode inválido")
    if body.mode == "one" and not body.usuario:
        raise HTTPException(400, "usuario requerido para mode='one'")

    df = pd.read_csv(config.CSV_CREDENCIALES, dtype=str).fillna("")

    if body.mode == "one":
        df = df[df["usuario"] == body.usuario]
        if df.empty:
            raise HTTPException(404, f"Usuario '{body.usuario}' no encontrado")
    elif body.mode == "pending":
        with con.cursor() as cur:
            cur.execute("SELECT usuario FROM participantes WHERE email_sent_at IS NULL")
            pendientes = {r[0] for r in cur.fetchall()}
        df = df[df["usuario"].isin(pendientes)]

    if df.empty:
        return {
            "ok": True, "message": "Nada que enviar",
            "sent": 0, "failed": 0, "skipped": 0, "results": [],
        }

    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not body.dry_run:
        raise HTTPException(400, "EMAIL_ENABLED=false. Actívalo o usa dry_run=true.")

    results = mailer.send_all(
        smtp, df, dry_run=body.dry_run, app_url=config.get_app_url()
    )

    if not body.dry_run:
        enviados = results.loc[results["status"] == "sent", "usuario"].tolist()
        if enviados:
            loader.mark_email_sent(con, enviados)

    ok_statuses = {"sent"} if not body.dry_run else {"sent", "dry_run"}
    sent_count = int(results["status"].isin(ok_statuses).sum())

    return {
        "ok": True,
        "dry_run": body.dry_run,
        "sent": sent_count,
        "failed": int((results["status"] == "failed").sum()),
        "skipped": int((results["status"] == "skipped").sum()),
        "results": results.to_dict(orient="records"),
    }


# ── Credenciales ──────────────────────────────────────
@router.get("/credentials/{usuario}")
def get_credentials(usuario: str):
    if not config.env_bool("ALLOW_ADMIN_PREVIEW", default=False):
        raise HTTPException(403, "Deshabilitado. Activa ALLOW_ADMIN_PREVIEW=true.")
    if not config.CSV_CREDENCIALES.exists():
        raise HTTPException(409, "credenciales.csv no existe.")

    df = pd.read_csv(config.CSV_CREDENCIALES, dtype=str).fillna("")
    row = df[df["usuario"] == usuario]
    if row.empty:
        raise HTTPException(404, f"Usuario '{usuario}' no está en credenciales.csv")

    r = row.iloc[0]
    return {
        "usuario": r["usuario"],
        "nombre": r.get("nombre", ""),
        "codigo": r["codigo"],
        "pin": r["pin"],
    }


# ── Procesamiento / carga de datos (wrappers .py) ─────
def _find_project_root() -> Path:
    """Busca hacia arriba el directorio que contiene data-load.py o data-processing.py."""
    current = Path(__file__).resolve().parent
    for _ in range(6):
        if (current / "data-load.py").exists() or (current / "data-processing.py").exists():
            return current
        current = current.parent
    # Fallback: /opt/render/project/src/src/api/routes/admin.py → parents[3]
    return Path(__file__).resolve().parents[3]


def _run_script(script_name: str, args: list[str] | None = None, timeout: int = 300) -> dict:
    project_root = _find_project_root()
    script_path = project_root / script_name
    if not script_path.exists():
        raise HTTPException(500, f"No existe {script_name} en {project_root}")

    cmd = [sys.executable, str(script_path)] + (args or [])
    try:
        result = subprocess.run(
            cmd,
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(504, f"{script_name} excedió el timeout de {timeout}s")
    except Exception as e:
        raise HTTPException(500, f"Error ejecutando {script_name}: {e}")

    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout[-8000:],
        "stderr": result.stderr[-8000:],
    }


class LoadDataRequest(BaseModel):
    recreate: bool = False


@router.post("/data/process")
def run_data_processing(con=Depends(get_db)):
    """Ejecuta data-processing.py (Excel → CSV con credenciales)."""
    return _run_script("data-processing.py", timeout=300)


@router.post("/data/load")
def run_data_load(body: LoadDataRequest | None = None, con=Depends(get_db)):
    """Ejecuta data-load.py (CSV → PostgreSQL)."""
    args = ["--recreate"] if (body and body.recreate) else []
    return _run_script("data-load.py", args=args, timeout=300)