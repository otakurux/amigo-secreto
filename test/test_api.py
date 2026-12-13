"""Tests de la API FastAPI (participante + admin + emails)."""

import sqlite3
import pytest
from fastapi.testclient import TestClient

from src import config, sorteo
from src.api.app import create_app


@pytest.fixture
def client(populated_db, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", populated_db)
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-token")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-para-tests-1234567890")
    return TestClient(create_app())


@pytest.fixture
def client_sorteado(client, populated_db):
    con = sqlite3.connect(populated_db)
    sorteo.ejecutar_sorteo(con, seed="test-seed")
    con.close()
    return client


def _login(client, usuario="analopez", codigo="ABCD-EF23", pin="1234"):
    r = client.post("/api/auth/participant/login", json={
        "usuario": usuario, "codigo": codigo, "pin": pin,
    })
    return r.json()["token"]


def _admin(client):
    r = client.post("/api/auth/admin/login", json={"token": "test-admin-token"})
    return r.json()["token"]


def _admin_headers(client):
    return {"Authorization": f"Bearer {_admin(client)}"}


# ── Health ──────────────────────────────────────────────
def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


# ── Login participante ──────────────────────────────────
def test_login_participante_ok(client):
    r = client.post("/api/auth/participant/login", json={
        "usuario": "analopez", "codigo": "ABCD-EF23", "pin": "1234",
    })
    assert r.status_code == 200
    assert r.json()["nombre"] == "Ana López"


def test_login_pin_incorrecto(client):
    r = client.post("/api/auth/participant/login", json={
        "usuario": "analopez", "codigo": "ABCD-EF23", "pin": "0000",
    })
    assert r.status_code == 401


def test_login_usuario_inexistente(client):
    r = client.post("/api/auth/participant/login", json={
        "usuario": "noexiste", "codigo": "X", "pin": "1",
    })
    assert r.status_code == 401


# ── Mi asignación ───────────────────────────────────────
def test_me_assignment_sin_sorteo(client):
    token = _login(client)
    r = client.get("/api/me/assignment", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 409


def test_me_assignment_sin_token(client):
    assert client.get("/api/me/assignment").status_code == 401


def test_me_assignment_con_sorteo(client_sorteado):
    token = _login(client_sorteado)
    r = client_sorteado.get("/api/me/assignment",
                            headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    d = r.json()["amigo_secreto"]
    for campo in ["nombre", "steam_usuario", "steam_perfil",
                  "steam_wishlist", "generos", "no_recibir"]:
        assert campo in d


def test_me_assignment_no_revela_datos_sensibles(client_sorteado):
    token = _login(client_sorteado)
    r = client_sorteado.get("/api/me/assignment",
                            headers={"Authorization": f"Bearer {token}"})
    d = r.json()["amigo_secreto"]
    for prohibido in ["email", "codigo", "pin_hash", "pin", "asignado_a"]:
        assert prohibido not in d


# ── Login admin ─────────────────────────────────────────
def test_admin_login_ok(client):
    r = client.post("/api/auth/admin/login", json={"token": "test-admin-token"})
    assert r.status_code == 200 and "token" in r.json()


def test_admin_login_incorrecto(client):
    r = client.post("/api/auth/admin/login", json={"token": "malo"})
    assert r.status_code == 401


# ── Endpoints admin ─────────────────────────────────────
def test_admin_stats(client):
    r = client.get("/api/admin/stats", headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json()["total_participantes"] == 3


def test_admin_participants(client):
    r = client.get("/api/admin/participants", headers=_admin_headers(client))
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 3
    for p in rows:
        assert "asignado_a" not in p


def test_admin_participants_sin_auth(client):
    assert client.get("/api/admin/participants").status_code == 401


def test_admin_participants_con_token_participante_rechazado(client):
    t = _login(client)
    r = client.get("/api/admin/participants",
                   headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 403


def test_admin_participant_detail(client):
    r = client.get("/api/admin/participants/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json()["nombre"] == "Ana López"


def test_admin_participant_detail_404(client):
    r = client.get("/api/admin/participants/no_existe",
                   headers=_admin_headers(client))
    assert r.status_code == 404


def test_admin_integrity(client_sorteado):
    r = client_sorteado.get("/api/admin/integrity",
                            headers=_admin_headers(client_sorteado))
    assert r.status_code == 200
    assert r.json()["integridad_ok"] is True


# ── Envío de emails (dry_run) ───────────────────────────
def test_send_email_one_dry_run(client, tmp_path, monkeypatch):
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
    monkeypatch.setattr(config, "CSV_CREDENCIALES", tmp_path / "no_existe.csv")
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 409


def test_send_email_one_usuario_inexistente_404(client, tmp_path, monkeypatch):
    csv = tmp_path / "credenciales.csv"
    csv.write_text("usuario,nombre,email,codigo,pin\nanalopez,Ana,ana@x.com,ABCD-EF23,1234\n",
                   encoding="utf-8")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)

    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "no_existe", "dry_run": True})
    assert r.status_code == 404


def test_send_email_mode_invalido_400(client, tmp_path, monkeypatch):
    csv = tmp_path / "credenciales.csv"
    csv.write_text("usuario\n", encoding="utf-8")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)

    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "inventado", "dry_run": True})
    assert r.status_code == 400


def test_send_email_one_sin_usuario_400(client, tmp_path, monkeypatch):
    csv = tmp_path / "credenciales.csv"
    csv.write_text("usuario\n", encoding="utf-8")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)

    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "dry_run": True})
    assert r.status_code == 400


def test_send_email_all_dry_run(client, tmp_path, monkeypatch):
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

# ══════════════════════════════════════════════════════════════
# Vista previa y credenciales (auditoría del admin)
# ══════════════════════════════════════════════════════════════
# ══════════════════════════════════════════════════════════════
# Detalle del participante (auditoría admin)
# ══════════════════════════════════════════════════════════════
def test_admin_detail_devuelve_todos_los_campos(client):
    r = client.get("/api/admin/participants/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 200
    p = r.json()
    # Campos declarados por el participante
    for campo in ["usuario", "nombre", "email", "whatsapp", "steam_usuario",
                  "steam_perfil", "steam_wishlist", "generos", "no_recibir",
                  "ampliacion", "email_sent_at", "has_assignment"]:
        assert campo in p, f"Falta campo '{campo}' en el detalle"
    assert p["nombre"] == "Ana López"


def test_admin_detail_no_incluye_asignado_a(client_sorteado):
    """🔒 El detalle sigue sin revelar el par regalador→regalado."""
    r = client_sorteado.get("/api/admin/participants/analopez",
                            headers=_admin_headers(client_sorteado))
    assert r.status_code == 200
    assert "asignado_a" not in r.json()


def test_admin_detail_sin_auth_401(client):
    assert client.get("/api/admin/participants/analopez").status_code == 401


def test_admin_detail_inexistente_404(client):
    r = client.get("/api/admin/participants/no_existe",
                   headers=_admin_headers(client))
    assert r.status_code == 404


def test_admin_detail_estado_email_null(client):
    r = client.get("/api/admin/participants/analopez",
                   headers=_admin_headers(client))
    assert r.json()["email_sent_at"] is None


def test_admin_detail_has_assignment_tras_sorteo(client_sorteado):
    r = client_sorteado.get("/api/admin/participants/analopez",
                            headers=_admin_headers(client_sorteado))
    assert r.json()["has_assignment"] == 1


# ══════════════════════════════════════════════════════════════
# Credenciales (para el botón "Copiar")
# ══════════════════════════════════════════════════════════════
def test_admin_credentials_ok(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_ADMIN_PREVIEW", "true")
    csv = tmp_path / "credenciales.csv"
    csv.write_text(
        "usuario,nombre,email,codigo,pin\n"
        "analopez,Ana López,ana@x.com,ABCD-EF23,1234\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)

    r = client.get("/api/admin/credentials/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 200
    assert r.json() == {
        "usuario": "analopez",
        "nombre":  "Ana López",
        "codigo":  "ABCD-EF23",
        "pin":     "1234",
    }


def test_admin_credentials_deshabilitado_403(client, monkeypatch):
    monkeypatch.setenv("ALLOW_ADMIN_PREVIEW", "false")
    r = client.get("/api/admin/credentials/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 403


def test_admin_credentials_sin_csv_409(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_ADMIN_PREVIEW", "true")
    monkeypatch.setattr(config, "CSV_CREDENCIALES", tmp_path / "no_existe.csv")
    r = client.get("/api/admin/credentials/analopez",
                   headers=_admin_headers(client))
    assert r.status_code == 409


def test_admin_credentials_usuario_inexistente_404(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_ADMIN_PREVIEW", "true")
    csv = tmp_path / "credenciales.csv"
    csv.write_text(
        "usuario,nombre,email,codigo,pin\nanalopez,Ana,a@x.com,ABCD-EF23,1234\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "CSV_CREDENCIALES", csv)
    r = client.get("/api/admin/credentials/no_existe",
                   headers=_admin_headers(client))
    assert r.status_code == 404