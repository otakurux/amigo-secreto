"""Configuración centralizada leída desde .env."""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


# ─────────────────────────────────────────────
# Rutas de archivos (CSVs y Excel)
# ─────────────────────────────────────────────
DATA_DIR          = Path(os.getenv("DATA_DIR", "data"))
EXCEL_LOCAL       = DATA_DIR / os.getenv("EXCEL_FILENAME", "respuestas_forms.xlsx")
CSV_PARTICIPANTES = DATA_DIR / os.getenv("CSV_PARTICIPANTES", "participantes.csv")
CSV_CREDENCIALES  = DATA_DIR / os.getenv("CSV_CREDENCIALES", "credenciales.csv")


# ─────────────────────────────────────────────
# Helpers de entorno
# ─────────────────────────────────────────────
def env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "sí"}


def get_database_url() -> str:
    """DSN de PostgreSQL. Falla si no está configurado."""
    v = os.getenv("DATABASE_URL", "").strip()
    if not v:
        raise RuntimeError(
            "Falta la variable 'DATABASE_URL' en el archivo .env.\n"
            "Ejemplo: postgresql://usuario:pass@host:5432/dbname"
        )
    # Render a veces entrega 'postgres://...' → psycopg acepta ambos
    return v


def get_db_schema() -> str | None:
    """
    Schema opcional. Solo lo usan los tests para aislar.
    En producción se queda en None → usa el search_path por defecto (public).
    """
    v = os.getenv("DB_SCHEMA", "").strip()
    return v or None


def get_file_id() -> str:
    v = os.getenv("FILE_ID", "").strip()
    if not v:
        raise RuntimeError("Falta la variable 'FILE_ID' en .env")
    return v


def get_export_format() -> str:
    return os.getenv("EXPORT_FORMAT", "xlsx").strip().lower()


def get_export_confirm() -> bool:
    return env_bool("EXPORT_CONFIRM", default=True)


def get_app_url() -> str:
    return os.getenv("APP_URL", "http://localhost:8000").strip()


def get_admin_token() -> str:
    return os.getenv("ADMIN_TOKEN", "").strip()


def get_smtp_config() -> dict:
    return {
        "host":     os.getenv("SMTP_HOST", "").strip(),
        "port":     int(os.getenv("SMTP_PORT", "").strip() or "587"),
        "user":     os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from":     os.getenv("SMTP_FROM", "no-reply@amigosecreto.local").strip(),
        "use_tls":  env_bool("SMTP_USE_TLS", default=True),
        "enabled":  env_bool("EMAIL_ENABLED", default=False),
        # Si está definida, se envía por la API HTTPS de Brevo (puerto 443) en vez de SMTP.
        "brevo_api_key": os.getenv("BREVO_API_KEY", "").strip(),
    }