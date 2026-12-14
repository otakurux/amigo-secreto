"""Endpoints del panel admin — protegidos y sin `asignado_a`."""

import os
import subprocess
import sys
import threading
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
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


# ── Alta de participantes (rutas específicas ANTES de /{usuario}) ──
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
    raw = await file.read()
    try:
        # utf-8-sig: Excel guarda los CSV con BOM y rompería el 1er encabezado
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "El CSV debe estar codificado en UTF-8")
    rows = admin.parse_csv(content)
    if not rows:
        raise HTTPException(400, "CSV vacío o sin encabezados válidos")
    return admin.add_participants(con, rows)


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


# ── Procesamiento / carga de datos (wrappers .py) ────
_data_lock = threading.Lock()   # evita dos ejecuciones simultáneas (doble clic)


def _find_project_root() -> Path:
    """Sube desde este archivo hasta encontrar data-load.py / data-processing.py."""
    current = Path(__file__).resolve().parent
    for _ in range(6):
        if (current / "data-load.py").exists() or (current / "data-processing.py").exists():
            return current
        current = current.parent
    return Path(__file__).resolve().parents[3]


def _run_script(script_name: str, args: list[str] | None = None, timeout: int = 300) -> dict:
    project_root = _find_project_root()
    script_path = project_root / script_name
    if not script_path.exists():
        raise HTTPException(500, f"No existe {script_name} en {project_root}")

    if not _data_lock.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un proceso de datos en ejecución. Espera a que termine.")

    # UTF-8 forzado: los scripts imprimen emojis y en Render el locale puede ser ASCII
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    try:
        result = subprocess.run(
            [sys.executable, str(script_path), *(args or [])],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(504, f"{script_name} excedió el timeout de {timeout}s")
    except Exception as e:
        raise HTTPException(500, f"Error ejecutando {script_name}: {e}")
    finally:
        _data_lock.release()

    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout[-8000:],
        "stderr": result.stderr[-8000:],
    }


class LoadDataRequest(BaseModel):
    recreate: bool = False


@router.post("/data/process")
def run_data_processing():
    """Ejecuta data-processing.py (Excel → CSV con credenciales)."""
    return _run_script("data-processing.py", timeout=300)


@router.post("/data/load")
def run_data_load(body: LoadDataRequest | None = None):
    """Ejecuta data-load.py (CSV → PostgreSQL). `recreate` borra y recrea las tablas."""
    args = ["--recreate"] if (body and body.recreate) else []
    return _run_script("data-load.py", args=args, timeout=300)
