"""Fixtures globales para todos los tests."""
import sys
import sqlite3
from pathlib import Path

import pytest
import pandas as pd
import hashlib

# Permite importar `src.*` sin instalar el paquete
sys.path.insert(0, str(Path(__file__).parent.parent))


# ──────────────────────────────────────────────────────────────
# Datos de prueba
# ──────────────────────────────────────────────────────────────

@pytest.fixture
def sample_df() -> pd.DataFrame:
    pins = ["1234", "5678", "9012"]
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
        "pin":            pins,
        "pin_hash":       [hashlib.sha256(p.encode()).hexdigest() for p in pins],
    })

@pytest.fixture
def sample_csv(tmp_path, sample_df) -> Path:
    p = tmp_path / "participantes.csv"
    sample_df.to_csv(p, index=False)
    return p


# ──────────────────────────────────────────────────────────────
# Bases de datos
# ──────────────────────────────────────────────────────────────
@pytest.fixture
def tmp_db(tmp_path) -> Path:
    """BD vacía con esquema completo (incluye vista admin)."""
    from src import loader
    db = tmp_path / "test.db"
    con = sqlite3.connect(db)
    loader.crear_esquema(con)
    con.close()
    return db


@pytest.fixture
def populated_db(tmp_db, sample_df):
    """BD con participantes cargados (sin emails, sin sorteo)."""
    from src import loader
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df)
    con.close()
    return tmp_db


@pytest.fixture
def db_emails_sent(populated_db):
    """BD con todos los emails marcados como enviados."""
    con = sqlite3.connect(populated_db)
    con.execute("UPDATE participantes SET email_sent_at = '2025-01-01T12:00:00'")
    con.commit()
    con.close()
    return populated_db


@pytest.fixture
def db_with_sorteo(populated_db):
    """Simula un sorteo válido entre 3 personas (permutación cíclica)."""
    con = sqlite3.connect(populated_db)
    con.executescript("""
        UPDATE participantes SET asignado_a = CASE usuario
            WHEN 'analopez'  THEN 'luisp'
            WHEN 'luisp'     THEN 'carlaruiz'
            WHEN 'carlaruiz' THEN 'analopez'
        END;
        UPDATE sorteo_meta SET semilla='deadbeefcafebabe' WHERE id=1;
    """)
    con.commit()
    con.close()
    return populated_db


@pytest.fixture
def db_fully_processed(db_with_sorteo):
    """BD lista: participantes + emails + sorteo."""
    con = sqlite3.connect(db_with_sorteo)
    con.execute("UPDATE participantes SET email_sent_at = '2025-01-01T12:00:00'")
    con.commit()
    con.close()
    return db_with_sorteo


# ──────────────────────────────────────────────────────────────
# SMTP
# ──────────────────────────────────────────────────────────────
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