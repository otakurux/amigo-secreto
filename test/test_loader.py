"""Tests del módulo de carga a SQLite."""
import sqlite3
import hashlib
import pytest
from src import loader


# ── Esquema ─────────────────────────────────────────────────────
def test_crear_esquema_tablas(tmp_db):
    con = sqlite3.connect(tmp_db)
    tablas = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    con.close()
    assert {"participantes", "sorteo_meta"}.issubset(tablas)


def test_crear_esquema_vista_admin(tmp_db):
    con = sqlite3.connect(tmp_db)
    vistas = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='view'"
    )}
    con.close()
    assert "admin_participants_view" in vistas


def test_esquema_tiene_email_sent_at(tmp_db):
    con = sqlite3.connect(tmp_db)
    cols = [r[1] for r in con.execute("PRAGMA table_info(participantes)")]
    con.close()
    assert "email_sent_at" in cols


def test_crear_esquema_idempotente(tmp_db):
    con = sqlite3.connect(tmp_db)
    loader.crear_esquema(con)  # no debe fallar
    loader.crear_esquema(con)
    con.close()


# ── Validación CSV ──────────────────────────────────────────────
def test_validar_csv_ok(sample_df):
    loader.validar_csv(sample_df)  # no lanza


def test_validar_csv_falta_columna(sample_df):
    with pytest.raises(ValueError, match="Faltan columnas"):
        loader.validar_csv(sample_df.drop(columns=["codigo"]))


def test_validar_csv_duplicados(sample_df):
    sample_df.loc[1, "usuario"] = sample_df.loc[0, "usuario"]
    with pytest.raises(ValueError, match="duplicados"):
        loader.validar_csv(sample_df)


def test_validar_csv_pin_hash_invalido(sample_df):
    sample_df.loc[0, "pin_hash"] = "abc"
    with pytest.raises(ValueError, match="pin_hash inválido"):
        loader.validar_csv(sample_df)


# ── Carga ───────────────────────────────────────────────────────
def test_cargar_inserta_todas_las_filas(tmp_db, sample_df):
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df)
    n = con.execute("SELECT COUNT(*) FROM participantes").fetchone()[0]
    con.close()
    assert n == len(sample_df)


def test_cargar_guarda_solo_pin_hash(tmp_db, sample_df):
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df)
    cols = [r[1] for r in con.execute("PRAGMA table_info(participantes)")]
    con.close()
    assert "pin_hash" in cols
    assert "pin" not in cols


def test_cargar_pone_asignado_a_null(tmp_db, sample_df):
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df)
    n = con.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0]
    con.close()
    assert n == 0


def test_cargar_actualiza_sorteo_meta(tmp_db, sample_df):
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df)
    total = con.execute("SELECT total FROM sorteo_meta WHERE id=1").fetchone()[0]
    con.close()
    assert total == len(sample_df)


# ── Login ───────────────────────────────────────────────────────
def test_verificar_login_ok(populated_db, sample_df):
    row = sample_df.iloc[0]
    ok, msg = loader.verificar_login(
        row["usuario"], row["codigo"], row["pin"], db_path=populated_db
    )
    assert ok is True
    assert row["nombre"] in msg


def test_verificar_login_pin_incorrecto(populated_db, sample_df):
    row = sample_df.iloc[0]
    ok, msg = loader.verificar_login(
        row["usuario"], row["codigo"], "0000", db_path=populated_db
    )
    assert ok is False
    assert "PIN" in msg


def test_verificar_login_usuario_inexistente(populated_db):
    ok, msg = loader.verificar_login("no_existe", "XXXX-XXXX", "1234",
                                     db_path=populated_db)
    assert ok is False
    assert "no encontrados" in msg


def test_verificar_login_bd_inexistente(tmp_path):
    ok, msg = loader.verificar_login("u", "c", "p",
                                     db_path=tmp_path / "no_existe.db")
    assert ok is False
    assert "No existe" in msg


# ── mark_email_sent ─────────────────────────────────────────────
def test_mark_email_sent_actualiza_columna(populated_db, sample_df):
    con = sqlite3.connect(populated_db)
    n = loader.mark_email_sent(con, ["analopez", "luisp"], "2025-01-01T00:00:00")
    con.close()
    assert n == 2

    con = sqlite3.connect(populated_db)
    rows = con.execute(
        "SELECT usuario, email_sent_at FROM participantes ORDER BY usuario"
    ).fetchall()
    con.close()
    d = dict(rows)
    assert d["analopez"] == "2025-01-01T00:00:00"
    assert d["luisp"]    == "2025-01-01T00:00:00"
    assert d["carlaruiz"] is None


def test_mark_email_sent_no_afecta_otros(populated_db):
    con = sqlite3.connect(populated_db)
    loader.mark_email_sent(con, ["analopez"])
    con.close()

    con = sqlite3.connect(populated_db)
    n = con.execute(
        "SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NOT NULL"
    ).fetchone()[0]
    con.close()
    assert n == 1


def test_mark_email_sent_usuario_inexistente(populated_db):
    con = sqlite3.connect(populated_db)
    loader.mark_email_sent(con, ["no_existe"])
    n = con.execute(
        "SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NOT NULL"
    ).fetchone()[0]
    con.close()
    assert n == 0