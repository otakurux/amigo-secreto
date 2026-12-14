"""Tests de src/loader.py — sin BD real (todo mockeado)."""

import hashlib
import pytest
from src import loader


# ── validar_csv (función pura) ────────────────────────
def test_validar_csv_ok(sample_df):
    loader.validar_csv(sample_df)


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


# ── crear_esquema ─────────────────────────────────────
def test_crear_esquema_ejecuta_sql(mock_con, mock_cur):
    loader.crear_esquema(mock_con)
    assert mock_cur.execute.call_count > 0
    assert mock_con.commit.called


def test_crear_esquema_incluye_tablas(mock_con, mock_cur):
    loader.crear_esquema(mock_con)
    all_sql = " ".join(str(c[0][0]) for c in mock_cur.execute.call_args_list)
    assert "participantes" in all_sql
    assert "sorteo_meta" in all_sql


def test_crear_esquema_incluye_vista_admin(mock_con, mock_cur):
    loader.crear_esquema(mock_con)
    all_sql = " ".join(str(c[0][0]) for c in mock_cur.execute.call_args_list)
    assert "admin_participants_view" in all_sql
    assert "has_assignment" in all_sql


def test_crear_esquema_vista_usa_expresion_segura(mock_con, mock_cur):
    """Verifica que la vista NO expone `asignado_a` como columna."""
    loader.crear_esquema(mock_con)
    view_sqls = [
        str(c[0][0]) for c in mock_cur.execute.call_args_list
        if "admin_participants_view" in str(c[0][0])
    ]
    assert view_sqls
    sql = " ".join(view_sqls)
    # La vista usa (asignado_a IS NOT NULL)::int AS has_assignment
    assert "IS NOT NULL" in sql or "is not null" in sql.lower()
    assert "has_assignment" in sql


# ── cargar ────────────────────────────────────────────
def test_cargar_inserta_todas_las_filas(mock_con, mock_cur, sample_df):
    loader.cargar(mock_con, sample_df)
    assert mock_cur.executemany.called
    args, _ = mock_cur.executemany.call_args
    rows = args[1]
    assert len(rows) == 3
    assert mock_con.commit.called


def test_cargar_actualiza_sorteo_meta(mock_con, mock_cur, sample_df):
    loader.cargar(mock_con, sample_df)
    all_sql = " ".join(str(c[0][0]) for c in mock_cur.execute.call_args_list)
    assert "sorteo_meta" in all_sql


# ── mark_email_sent ───────────────────────────────────
def test_mark_email_sent_actualiza_columna(mock_con, mock_cur):
    mock_cur.rowcount = 2
    n = loader.mark_email_sent(mock_con, ["analopez", "luisp"], "2025-01-01T00:00:00")
    assert n == 2
    assert mock_cur.executemany.called
    args, _ = mock_cur.executemany.call_args
    updates = args[1]
    assert len(updates) == 2
    assert all(u[0] == "2025-01-01T00:00:00" for u in updates)
    assert {u[1] for u in updates} == {"analopez", "luisp"}


def test_mark_email_sent_usa_timestamp_auto(mock_con, mock_cur):
    mock_cur.rowcount = 1
    loader.mark_email_sent(mock_con, ["analopez"])
    args, _ = mock_cur.executemany.call_args
    ts = args[1][0][0]
    assert "T" in ts or "-" in ts  # formato ISO


def test_mark_email_sent_retorna_rowcount(mock_con, mock_cur):
    mock_cur.rowcount = 0
    assert loader.mark_email_sent(mock_con, ["no_existe"]) == 0


# ── verificar_login (mockea db.connect) ───────────────
def test_verificar_login_ok(mocker, mock_con, mock_cur):
    mocker.patch("src.loader.db.connect", return_value=mock_con)
    mock_cur.fetchone.return_value = (
        "Ana López",
        hashlib.sha256(b"1234").hexdigest(),
    )
    ok, msg = loader.verificar_login("analopez", "ABCD-EF23", "1234")
    assert ok is True
    assert "Ana López" in msg


def test_verificar_login_pin_incorrecto(mocker, mock_con, mock_cur):
    mocker.patch("src.loader.db.connect", return_value=mock_con)
    mock_cur.fetchone.return_value = (
        "Ana López",
        hashlib.sha256(b"1234").hexdigest(),
    )
    ok, msg = loader.verificar_login("analopez", "ABCD-EF23", "0000")
    assert ok is False
    assert "PIN" in msg


def test_verificar_login_usuario_inexistente(mocker, mock_con, mock_cur):
    mocker.patch("src.loader.db.connect", return_value=mock_con)
    mock_cur.fetchone.return_value = None
    ok, msg = loader.verificar_login("no_existe", "XXXX-XXXX", "1234")
    assert ok is False
    assert "no encontrados" in msg


def test_verificar_login_error_conexion(mocker):
    mocker.patch("src.loader.db.connect", side_effect=Exception("sin red"))
    ok, msg = loader.verificar_login("u", "c", "p")
    assert ok is False
    assert "No se pudo conectar" in msg

def test_cargar_cifra_el_pin(mock_con, mock_cur, sample_df, monkeypatch):
    monkeypatch.setenv("PIN_ENCRYPTION_KEY",
        "Xq7KfP2mR9vNcL4hJ8tYbW5aZ3nMdG6sQeU1iF0o=")
    loader.cargar(mock_con, sample_df)
    args, _ = mock_cur.executemany.call_args
    rows = args[1]
    idx_pin_encrypted = loader.COLUMNAS_INSERT.index("pin_encrypted")
    for r in rows:
        assert r[idx_pin_encrypted].startswith("gAAAAA")  # prefijo Fernet