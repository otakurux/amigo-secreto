"""Fixtures globales. Cada test corre en un schema aislado de PostgreSQL."""

import sys
import uuid
import psycopg
import pytest
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src import config, db


# ─────────────────────────────────────────────
# Schema aislado por test
# ─────────────────────────────────────────────
@pytest.fixture
def pg_schema(monkeypatch):
    dsn = config.get_database_url()

    # Crear schema único
    admin_con = psycopg.connect(dsn, autocommit=True)
    schema = f"test_{uuid.uuid4().hex[:8]}"
    with admin_con.cursor() as cur:
        cur.execute(f"CREATE SCHEMA {schema}")

    # Todos los tests usan este schema (vía search_path)
    monkeypatch.setenv("DB_SCHEMA", schema)

    yield schema

    # Cleanup
    with admin_con.cursor() as cur:
        cur.execute(f"DROP SCHEMA {schema} CASCADE")
    admin_con.close()


# ─────────────────────────────────────────────
# Datos de prueba
# ─────────────────────────────────────────────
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
        "pin_hash":       [
            "03ac674216f3e15c761ee1a5e255f067953623c8b388b4459e13f978d7c846f4",  # sha256("1234")
            "f8638b979b2f4f793ddb6dbd197e0ee25a7a6ea32b0ae22f5e3c5d119d839e75",
            "8cce10345c5e1de90d277b9869465f5972b828afbbbfd7ef08b1d835eedee993",
        ],
    })


# ─────────────────────────────────────────────
# Bases de datos
# ─────────────────────────────────────────────
@pytest.fixture
def tmp_db(pg_schema):
    """Esquema PostgreSQL vacío con tablas y vista creadas."""
    from src import loader
    con = db.connect()
    try:
        loader.crear_esquema(con)
    finally:
        con.close()
    return pg_schema  # el test no necesita el path, solo saber que existe


@pytest.fixture
def populated_db(tmp_db, sample_df):
    from src import loader
    con = db.connect()
    try:
        loader.cargar(con, sample_df)
    finally:
        con.close()
    return tmp_db


@pytest.fixture
def db_emails_sent(populated_db):
    con = db.connect()
    try:
        with con.cursor() as cur:
            cur.execute("UPDATE participantes SET email_sent_at = '2025-01-01T12:00:00'")
        con.commit()
    finally:
        con.close()
    return populated_db


@pytest.fixture
def db_with_sorteo(populated_db):
    con = db.connect()
    try:
        with con.cursor() as cur:
            cur.execute("""
                UPDATE participantes SET asignado_a = CASE usuario
                    WHEN 'analopez'  THEN 'luisp'
                    WHEN 'luisp'     THEN 'carlaruiz'
                    WHEN 'carlaruiz' THEN 'analopez'
                END
            """)
            cur.execute("UPDATE sorteo_meta SET semilla='deadbeefcafebabe' WHERE id=1")
        con.commit()
    finally:
        con.close()
    return populated_db


@pytest.fixture
def db_fully_processed(db_with_sorteo):
    con = db.connect()
    try:
        with con.cursor() as cur:
            cur.execute("UPDATE participantes SET email_sent_at = '2025-01-01T12:00:00'")
        con.commit()
    finally:
        con.close()
    return db_with_sorteo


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