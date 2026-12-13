"""Tests del módulo de sorteo."""

import sqlite3
import pytest
from src import sorteo, loader, admin


def test_sorteo_basico(populated_db):
    con = sqlite3.connect(populated_db)
    r = sorteo.ejecutar_sorteo(con)
    con.close()
    assert r["total"] == 3
    assert r["seed"]

    con = sqlite3.connect(populated_db)
    n = con.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0]
    con.close()
    assert n == 3


def test_sorteo_sin_auto_asignacion(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con)
    rows = con.execute("SELECT usuario, asignado_a FROM participantes").fetchall()
    con.close()
    for u, a in rows:
        assert u != a


def test_sorteo_biyeccion(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con)
    rows = con.execute("SELECT usuario, asignado_a FROM participantes").fetchall()
    con.close()
    receptores = [r[1] for r in rows]
    assert len(receptores) == len(set(receptores))
    assert set(receptores) == {r[0] for r in rows}


def test_sorteo_falla_si_ya_hay_asignaciones(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con)
    with pytest.raises(ValueError, match="Ya hay"):
        sorteo.ejecutar_sorteo(con)
    con.close()


def test_sorteo_con_uno_falla(tmp_db, sample_df):
    con = sqlite3.connect(tmp_db)
    loader.cargar(con, sample_df.iloc[:1])
    with pytest.raises(ValueError, match="al menos 2"):
        sorteo.ejecutar_sorteo(con)
    con.close()


def test_sorteo_con_dos_es_reciproco(populated_db):
    con = sqlite3.connect(populated_db)
    con.execute("DELETE FROM participantes WHERE usuario='carlaruiz'")
    con.commit()
    sorteo.ejecutar_sorteo(con)
    rows = dict(con.execute("SELECT usuario, asignado_a FROM participantes").fetchall())
    con.close()
    assert rows["analopez"] == "luisp"
    assert rows["luisp"] == "analopez"


def test_sorteo_reproducible_con_seed(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con, seed="fijo")
    a = dict(con.execute("SELECT usuario, asignado_a FROM participantes").fetchall())
    sorteo.reset_sorteo(con)
    sorteo.ejecutar_sorteo(con, seed="fijo")
    b = dict(con.execute("SELECT usuario, asignado_a FROM participantes").fetchall())
    con.close()
    assert a == b


def test_sorteo_actualiza_meta(populated_db):
    con = sqlite3.connect(populated_db)
    r = sorteo.ejecutar_sorteo(con)
    row = con.execute("SELECT fecha, total, semilla FROM sorteo_meta WHERE id=1").fetchone()
    con.close()
    assert row[1] == 3 and row[2] == r["seed"]


def test_reset_sorteo(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con)
    n = sorteo.reset_sorteo(con)
    con.close()
    assert n == 3

    con = sqlite3.connect(populated_db)
    assert con.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0] == 0
    con.close()


def test_sorteo_pasa_validacion_integridad(populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con)
    r = admin.validate_sorteo_integrity(con)
    con.close()
    assert r["integridad_ok"] is True