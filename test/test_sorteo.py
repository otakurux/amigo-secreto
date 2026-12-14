"""Tests de src/sorteo.py — sin BD real (todo mockeado)."""

import pytest # type: ignore
from src import sorteo


def _setup_usuarios(mock_cur, usuarios=("analopez", "luisp", "carlaruiz"), ya_asignados=0):
    mock_cur.fetchone.return_value = (ya_asignados,)
    mock_cur.fetchall.return_value = [(u,) for u in usuarios]


def test_sorteo_basico(mock_con, mock_cur):
    _setup_usuarios(mock_cur)
    r = sorteo.ejecutar_sorteo(mock_con, seed="test-seed")
    assert r["total"] == 3
    assert r["seed"] == "test-seed"
    assert mock_cur.executemany.called


def test_sorteo_sin_auto_asignacion(mock_con, mock_cur):
    _setup_usuarios(mock_cur)
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    args, _ = mock_cur.executemany.call_args
    updates = args[1]
    for asignado, usuario in updates:
        assert asignado != usuario


def test_sorteo_biyeccion(mock_con, mock_cur):
    _setup_usuarios(mock_cur)
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    args, _ = mock_cur.executemany.call_args
    updates = args[1]
    regaladores = [u[1] for u in updates]
    receptores  = [u[0] for u in updates]
    assert set(regaladores) == set(receptores)
    assert len(set(receptores)) == len(receptores)


def test_sorteo_falla_si_ya_hay_asignaciones(mock_con, mock_cur):
    _setup_usuarios(mock_cur, ya_asignados=3)
    with pytest.raises(ValueError, match="Ya hay"):
        sorteo.ejecutar_sorteo(mock_con)


def test_sorteo_con_uno_falla(mock_con, mock_cur):
    _setup_usuarios(mock_cur, usuarios=("analopez",))
    with pytest.raises(ValueError, match="al menos 2"):
        sorteo.ejecutar_sorteo(mock_con)


def test_sorteo_con_dos_es_reciproco(mock_con, mock_cur):
    _setup_usuarios(mock_cur, usuarios=("analopez", "luisp"))
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    args, _ = mock_cur.executemany.call_args
    pairs = {(a, b) for a, b in args[1]}
    assert ("analopez", "luisp") in pairs or ("luisp", "analopez") in pairs


def test_sorteo_reproducible_con_seed(mock_con, mock_cur):
    _setup_usuarios(mock_cur)
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    updates1 = mock_cur.executemany.call_args[0][1]

    mock_cur.reset_mock()
    _setup_usuarios(mock_cur)
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    updates2 = mock_cur.executemany.call_args[0][1]

    assert updates1 == updates2


def test_sorteo_actualiza_meta(mock_con, mock_cur):
    _setup_usuarios(mock_cur)
    sorteo.ejecutar_sorteo(mock_con, seed="fixed")
    all_sql = " ".join(str(c[0][0]) for c in mock_cur.execute.call_args_list)
    assert "sorteo_meta" in all_sql


def test_reset_sorteo(mock_con, mock_cur):
    mock_cur.rowcount = 3
    assert sorteo.reset_sorteo(mock_con) == 3
    all_sql = " ".join(str(c[0][0]) for c in mock_cur.execute.call_args_list)
    assert "asignado_a = NULL" in all_sql


def test_reset_sorteo_retorna_cero_si_nada(mock_con, mock_cur):
    mock_cur.rowcount = 0
    assert sorteo.reset_sorteo(mock_con) == 0