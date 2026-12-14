"""Tests de la API — sin BD real (dependency_overrides + mocks)."""

import hashlib
import pytest # type: ignore
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.deps import get_db


@pytest.fixture
def client(mock_con, monkeypatch):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: mock_con
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-token")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-para-tests-1234567890")
    return TestClient(app)


def _login(client, mock_cur, pin="1234"):
    mock_cur.fetchone.return_value = (
        "Ana López", hashlib.sha256(pin.encode()).hexdigest(),
    )
    r = client.post("/api/auth/participant/login", json={
        "usuario": "analopez", "codigo": "ABCD-EF23", "pin": pin,
    })
    return r.json()["token"]


def _admin_headers(client):
    r = client.post("/api/auth/admin/login", json={"token": "test-admin-token"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _fake_participant(usuario="analopez"):
    return {
        "usuario": usuario, "nombre": "Ana López", "email": "ana@x.com",
        "whatsapp": "111", "steam_usuario": "anita",
        "steam_perfil": "https://s/a", "steam_wishlist": "https://w/a",
        "generos": "RPG", "no_recibir": "nada", "ampliacion": "$2",
        "email_sent_at": None, "has_assignment": 0,
    }


# ── Health ────────────────────────────────────────────
def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# ── Login participante ────────────────────────────────
def test_login_participante_ok(client, mock_cur):
    mock_cur.fetchone.return_value = (
        "Ana López", hashlib.sha256(b"1234").hexdigest(),
    )
    r = client.post("/api/auth/participant/login", json={
        "usuario": "analopez", "codigo": "ABCD-EF23", "pin": "1234",
    })
    assert r.status_code == 200
    assert r.json()["nombre"] == "Ana López"


def test_login_pin_incorrecto(client, mock_cur):
    mock_cur.fetchone.return_value = (
        "Ana López", hashlib.sha256(b"1234").hexdigest(),
    )
    r = client.post("/api/auth/participant/login", json={
        "usuario": "analopez", "codigo": "ABCD-EF23", "pin": "0000",
    })
    assert r.status_code == 401


def test_login_usuario_inexistente(client, mock_cur):
    mock_cur.fetchone.return_value = None
    r = client.post("/api/auth/participant/login", json={
        "usuario": "noexiste", "codigo": "X", "pin": "1",
    })
    assert r.status_code == 401


# ── Mi asignación ─────────────────────────────────────
def test_me_assignment_sin_sorteo(client, mock_cur):
    token = _login(client, mock_cur)
    mock_cur.fetchone.return_value = ("analopez", None)
    r = client.get("/api/me/assignment",
                   headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 409


def test_me_assignment_sin_token(client):
    assert client.get("/api/me/assignment").status_code == 401


def test_me_assignment_sin_sorteo(client, mock_cur):
    token = _login(client, mock_cur)
    # El endpoint hace: SELECT asignado_a FROM participantes → 1 sola columna
    # asignado_a = NULL → (None,)  →  row[0] falsy  →  HTTPException(409)
    mock_cur.fetchone.return_value = (None,)
    r = client.get("/api/me/assignment",
                   headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 409


def test_me_assignment_no_revela_datos_sensibles(client, mock_cur):
    token = _login(client, mock_cur)
    mock_cur.fetchone.side_effect = [
        ("luisp",),
        ("Luis Pérez", "luisito", "https://s/l", "https://w/l", "FPS", "nada"),
    ]
    r = client.get("/api/me/assignment",
                   headers={"Authorization": f"Bearer {token}"})
    d = r.json()["amigo_secreto"]
    for prohibido in ["email", "codigo", "pin_hash", "pin", "asignado_a"]:
        assert prohibido not in d


# ── Admin login ───────────────────────────────────────
def test_admin_login_ok(client):
    r = client.post("/api/auth/admin/login", json={"token": "test-admin-token"})
    assert r.status_code == 200
    assert "token" in r.json()


def test_admin_login_incorrecto(client):
    assert client.post("/api/auth/admin/login", json={"token": "malo"}).status_code == 401


# ── Admin endpoints ───────────────────────────────────
def test_admin_stats(client, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (0,), (0,), None]
    r = client.get("/api/admin/stats", headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json()["total_participantes"] == 3


def test_admin_participants(client, mock_cur):
    mock_cur.fetchall.return_value = [
        _fake_participant("analopez"), _fake_participant("luisp"),
    ]
    r = client.get("/api/admin/participants", headers=_admin_headers(client))
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 2
    for p in rows:
        assert "asignado_a" not in p


def test_admin_participants_sin_auth(client):
    assert client.get("/api/admin/participants").status_code == 401


def test_admin_participants_con_token_participante_rechazado(client, mock_cur):
    token = _login(client, mock_cur)
    r = client.get("/api/admin/participants",
                   headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_admin_participant_detail(client, mock_cur):
    mock_cur.fetchone.return_value = _fake_participant()
    r = client.get("/api/admin/participants/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json()["nombre"] == "Ana López"


def test_admin_participant_detail_404(client, mock_cur):
    mock_cur.fetchone.return_value = None
    r = client.get("/api/admin/participants/no_existe",
                   headers=_admin_headers(client))
    assert r.status_code == 404


def test_admin_integrity(client, mock_cur):
    mock_cur.fetchone.side_effect = [(3,), (3,), (0,), (0,), (0,)]
    r = client.get("/api/admin/integrity", headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json()["integridad_ok"] is True


# ── Envío de emails ───────────────────────────────────
def test_send_email_one_dry_run(client, tmp_path, monkeypatch):
    from src import config
    csv = tmp_path / "credenciales.csv"
    csv.write_text(
        "usuario,nombre,email,codigo,pin\n"
        "analopez,Ana López,ana@x.com,ABCD-EF23,1234\n"
        "luisp,Luis Pérez,luis@x.com,GHJK-LM45,5678\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 1


def test_send_email_one_sin_csv_409(client, tmp_path, monkeypatch):
    from src import config
    monkeypatch.setattr(config, "CSV_CREDENCIALES", tmp_path / "no_existe.csv")
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 409


def test_send_email_mode_invalido_400(client, tmp_path, monkeypatch):
    from src import config
    csv = tmp_path / "credenciales.csv"
    csv.write_text("usuario\n", encoding="utf-8")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "inventado", "dry_run": True})
    assert r.status_code == 400


def test_send_email_one_sin_usuario_400(client, tmp_path, monkeypatch):
    from src import config
    csv = tmp_path / "credenciales.csv"
    csv.write_text("usuario\n", encoding="utf-8")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "dry_run": True})
    assert r.status_code == 400


def test_send_email_all_dry_run(client, tmp_path, monkeypatch):
    from src import config
    csv = tmp_path / "credenciales.csv"
    csv.write_text(
        "usuario,nombre,email,codigo,pin\n"
        "analopez,Ana,ana@x.com,ABCD-EF23,1234\n"
        "luisp,Luis,luis@x.com,GHJK-LM45,5678\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "all", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 2

def test_send_email_one_usa_pin_de_bd(client, mock_cur, mock_con, monkeypatch):
    from src import crypto
    monkeypatch.setenv("PIN_ENCRYPTION_KEY",
        "Xq7KfP2mR9vNcL4hJ8tYbW5aZ3nMdG6sQeU1iF0o=")
    pin_enc = crypto.encrypt_pin("1234")
    mock_cur.fetchall.return_value = [
        ("analopez", "Ana", "ana@x.com", "ABCD-EF23", pin_enc),
    ]
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 1