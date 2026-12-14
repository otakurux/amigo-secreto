"""Fixtures globales. Todos los tests usan mocks — sin BD real."""

import sys
import hashlib
import pytest # type: ignore
import pandas as pd
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))


# Hashes reales para que verificar_login funcione con pins predecibles
PIN_1234_HASH = hashlib.sha256(b"1234").hexdigest()
PIN_5678_HASH = hashlib.sha256(b"5678").hexdigest()
PIN_9012_HASH = hashlib.sha256(b"9012").hexdigest()


@pytest.fixture(autouse=True)
def _pin_key(monkeypatch):
    """Clave Fernet válida: loader/admin cifran el PIN al insertar."""
    monkeypatch.setenv("PIN_ENCRYPTION_KEY",
                       "9NacOSCnT6hF90Gda_OjLp-DI9bYYPvCNAEv1qjT-_I=")


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame({
        "timestamp":      ["2025-01-01 10:00", "2025-01-01 10:05", "2025-01-01 10:10"],
        "nombre":         ["Ana López", "Luis Pérez", "Carla Ruiz"],
        "email":          ["ana@x.com", "luis@x.com", "carla@x.com"],
        "whatsapp":       ["111", "222", "333"],
        "steam_usuario":  ["anita", "luisito", "carlita"],
        "steam_perfil":   ["https://s/a", "https://s/l", "https://s/c"],
        "steam_wishlist": ["https://w/a", "https://w/l", "https://w/c"],
        "generos":        ["RPG", "FPS", "Indie"],
        "no_recibir":     ["nada", "nada", "nada"],
        "ampliacion":     ["$2", "$0", "$5"],
        "usuario":        ["analopez", "luisp", "carlaruiz"],
        "codigo":         ["ABCD-EF23", "GHJK-LM45", "NPQR-ST67"],
        "pin":            ["1234", "5678", "9012"],
        "pin_hash":       [PIN_1234_HASH, PIN_5678_HASH, PIN_9012_HASH],
    })


@pytest.fixture
def mock_con():
    """Mock de psycopg.Connection. `with con.cursor() as cur:` funciona."""
    con = MagicMock()
    cur = MagicMock()
    cur.__enter__ = MagicMock(return_value=cur)
    cur.__exit__  = MagicMock(return_value=False)
    con.cursor.return_value = cur
    return con


@pytest.fixture
def mock_cur(mock_con):
    """Acceso directo al cursor para configurar `fetchone/fetchall/rowcount`."""
    return mock_con.cursor.return_value


@pytest.fixture
def smtp_config() -> dict:
    return {
        "host":     "smtp.test.local",
        "port":     587,
        "user":     "test@test.local",
        "password": "secret",
        "from":     "amigo@test.local",
        "use_tls":  True,
        "enabled":  True,
    }