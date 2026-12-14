"""Tests de src/admin.py — sin BD real (todo mockeado)."""

import pytest # type: ignore
from src import admin


# ── Autenticación ──────────────────────────────────────
def test_admin_token_valido(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("super-secret") is True


def test_admin_token_incorrecto(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("otro") is False


def test_admin_token_vacio_rechaza(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("") is False
    assert admin.verify_admin_token(None) is False


def test_admin_token_sin_configurar_rechaza(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert admin.verify_admin_token("cualquier") is False


# ── get_stats ──────────────────────────────────────────
def test_get_stats_bd_vacia(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(0,), (0,), (0,), None]
    stats = admin.get_stats(mock_con)
    assert stats["total_participantes"] == 0
    assert stats["sorteo_ejecutado"] is False


def test_get_stats_tras_carga(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (0,), (0,), None]
    stats = admin.get_stats(mock_con)
    assert stats["total_participantes"] == 3
    assert stats["emails_pendientes"] == 3
    assert stats["asignaciones_pendientes"] == 3
    assert stats["sorteo_ejecutado"] is False


def test_get_stats_emails_enviados(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (3,), (0,), None]
    stats = admin.get_stats(mock_con)
    assert stats["emails_enviados"] == 3
    assert stats["emails_pendientes"] == 0


def test_get_stats_tras_sorteo(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [
        (3,), (0,), (3,),
        ("2025-01-01T00:00:00", 3, "deadbeefcafebabe"),
    ]
    stats = admin.get_stats(mock_con)
    assert stats["asignaciones_hechas"] == 3
    assert stats["sorteo_ejecutado"] is True


def test_stats_no_expone_semilla_completa(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [
        (3,), (0,), (3,),
        ("2025-01-01T00:00:00", 3, "deadbeefcafebabe"),
    ]
    stats = admin.get_stats(mock_con)
    assert stats["sorteo_semilla_preview"] != "deadbeefcafebabe"
    assert len(stats["sorteo_semilla_preview"]) == 9


# ── list_participants_summary ──────────────────────────
def _fake_participant(usuario="analopez", has_assignment=0, email_sent_at=None):
    return {
        "usuario": usuario, "nombre": "Ana López", "email": "ana@x.com",
        "whatsapp": "111", "steam_usuario": "anita",
        "steam_perfil": "https://s/a", "steam_wishlist": "https://w/a",
        "generos": "RPG", "no_recibir": "nada", "ampliacion": "$2",
        "email_sent_at": email_sent_at,
        "has_assignment": has_assignment,
    }


def test_list_participants_devuelve_todos(mock_con, mock_cur):
    mock_cur.fetchall.return_value = [
        _fake_participant("analopez"),
        _fake_participant("luisp"),
        _fake_participant("carlaruiz"),
    ]
    rows = admin.list_participants_summary(mock_con)
    assert len(rows) == 3
    assert {r["usuario"] for r in rows} == {"analopez", "luisp", "carlaruiz"}


def test_list_participants_no_incluye_asignado_a(mock_con, mock_cur):
    """🔒 Bloqueante: si aparece, hay fuga de datos."""
    mock_cur.fetchall.return_value = [_fake_participant()]
    rows = admin.list_participants_summary(mock_con)
    for p in rows:
        assert "asignado_a" not in p


def test_list_participants_si_expone_has_assignment(mock_con, mock_cur):
    mock_cur.fetchall.return_value = [_fake_participant(has_assignment=0)]
    rows = admin.list_participants_summary(mock_con)
    assert all(p["has_assignment"] == 0 for p in rows)


def test_list_participants_has_assignment_tras_sorteo(mock_con, mock_cur):
    mock_cur.fetchall.return_value = [_fake_participant(has_assignment=1)]
    rows = admin.list_participants_summary(mock_con)
    assert all(p["has_assignment"] == 1 for p in rows)


def test_list_participants_email_sent_at_null(mock_con, mock_cur):
    mock_cur.fetchall.return_value = [_fake_participant(email_sent_at=None)]
    rows = admin.list_participants_summary(mock_con)
    for p in rows:
        assert p["email_sent_at"] is None


def test_list_participants_email_sent_at_poblado(mock_con, mock_cur):
    ts = "2025-01-01T12:00:00"
    mock_cur.fetchall.return_value = [_fake_participant(email_sent_at=ts)]
    rows = admin.list_participants_summary(mock_con)
    for p in rows:
        assert p["email_sent_at"] == ts


def test_list_participants_incluye_campos_utiles(mock_con, mock_cur):
    mock_cur.fetchall.return_value = [_fake_participant()]
    rows = admin.list_participants_summary(mock_con)
    esperados = {
        "usuario", "nombre", "email", "whatsapp",
        "steam_usuario", "steam_perfil", "steam_wishlist",
        "generos", "no_recibir", "ampliacion",
        "email_sent_at", "has_assignment",
    }
    assert esperados.issubset(rows[0].keys())


# ── get_participant_detail ─────────────────────────────
def test_detail_devuelve_datos(mock_con, mock_cur):
    mock_cur.fetchone.return_value = _fake_participant()
    p = admin.get_participant_detail(mock_con, "analopez")
    assert p is not None
    assert p["nombre"] == "Ana López"
    assert p["email"] == "ana@x.com"


def test_detail_no_incluye_asignado_a(mock_con, mock_cur):
    """🔒 Bloqueante."""
    mock_cur.fetchone.return_value = _fake_participant()
    p = admin.get_participant_detail(mock_con, "analopez")
    assert "asignado_a" not in p


def test_detail_usuario_inexistente(mock_con, mock_cur):
    mock_cur.fetchone.return_value = None
    assert admin.get_participant_detail(mock_con, "no_existe") is None


# ── validate_sorteo_integrity ──────────────────────────
def test_integridad_sin_sorteo(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (0,), (0,), (0,), (0,)]
    r = admin.validate_sorteo_integrity(mock_con)
    assert r["integridad_ok"] is False
    assert r["checks"]["todos_asignados"] is False


def test_integridad_sorteo_valido(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (3,), (0,), (0,), (0,)]
    r = admin.validate_sorteo_integrity(mock_con)
    assert r["integridad_ok"] is True
    assert all(r["checks"].values())


def test_integridad_detecta_auto_asignacion(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (3,), (1,), (0,), (0,)]
    r = admin.validate_sorteo_integrity(mock_con)
    assert r["checks"]["sin_auto_asignacion"] is False
    assert r["integridad_ok"] is False


def test_integridad_detecta_receptor_duplicado(mock_con, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (3,), (0,), (0,), (1,)]
    r = admin.validate_sorteo_integrity(mock_con)
    assert r["checks"]["sin_receptores_duplicados"] is False


def test_integridad_no_revela_pares(mock_con, mock_cur):
    """🔒 Solo booleanos y conteos, nunca pares regalador→regalado."""
    mock_cur.fetchone.side_effect = [(3,), (3,), (0,), (0,), (0,)]
    r = admin.validate_sorteo_integrity(mock_con)
    flat = str(r)
    assert "analopez" not in flat
    assert "luisp" not in flat
    assert "carlaruiz" not in flat

# ── add_participants / parse_csv ──────────────────────
def test_parse_csv_ignora_columnas_extra_y_recorta():
    from src import admin as admin_mod
    rows = admin_mod.parse_csv("usuario,nombre,email,otra\n  ana , Ana ,ana@x.com,zzz\n")
    assert rows[0]["usuario"] == "ana" and rows[0]["nombre"] == "Ana"
    assert "otra" not in rows[0]


def test_add_participants_omite_incompletos_e_inserta_con_credenciales(mock_con, mock_cur):
    from src import admin as admin_mod
    res = admin_mod.add_participants(mock_con, [
        {"usuario": "ana", "nombre": "Ana", "email": "ana@x.com"},
        {"usuario": "", "nombre": "Sin usuario", "email": "s@x.com"},
        {"usuario": "luis", "nombre": "Luis", "email": ""},
    ])
    assert res == {"insertados": 1, "omitidos": 2}
    params = mock_cur.execute.call_args[0][1]
    codigo, pin_hash, pin_enc = params[-3:]
    assert len(codigo) == 9 and codigo[4] == "-"       # formato XXXX-XXXX
    assert len(pin_hash) == 64                         # sha256 hex
    assert pin_enc.startswith("gAAAAA")                # token Fernet
    assert mock_con.commit.called
