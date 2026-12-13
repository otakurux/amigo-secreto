"""
Configuración centralizada leída desde .env.

Diseño:
  · `load_dotenv()` se ejecuta UNA vez aquí, no en cada módulo.
  · Las rutas se resuelven a nivel de módulo (constantes).
  · Los valores sensibles (FILE_ID, ADMIN_TOKEN, SMTP) se leen con
    getters perezosos para que los tests puedan importar sin .env completo.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


# ──────────────────────────────────────────────────────────────
# Rutas
# ──────────────────────────────────────────────────────────────
DATA_DIR          = Path(os.getenv("DATA_DIR", "data"))
EXCEL_LOCAL       = DATA_DIR / os.getenv("EXCEL_FILENAME", "respuestas_forms.xlsx")
CSV_PARTICIPANTES = DATA_DIR / os.getenv("CSV_PARTICIPANTES", "participantes.csv")
CSV_CREDENCIALES  = DATA_DIR / os.getenv("CSV_CREDENCIALES", "credenciales.csv")
DB_PATH           = DATA_DIR / os.getenv("DB_FILENAME", "amigo_secreto.db")


# ──────────────────────────────────────────────────────────────
# Helpers de entorno
# ──────────────────────────────────────────────────────────────
def env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "sí"}


def get_file_id() -> str:
    v = os.getenv("FILE_ID", "").strip()
    if not v:
        raise RuntimeError(
            "Falta la variable 'FILE_ID' en el archivo .env.\n"
            "Copia .env.example a .env y rellénala."
        )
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
        "port":     int(os.getenv("SMTP_PORT", "587")),
        "user":     os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from":     os.getenv("SMTP_FROM", "no-reply@amigosecreto.local").strip(),
        "use_tls":  env_bool("SMTP_USE_TLS", default=True),
        "enabled":  env_bool("EMAIL_ENABLED", default=False),
    }