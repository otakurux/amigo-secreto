"""Tests de la API — sin BD real (dependency_overrides + mocks)."""

import hashlib
import pytest  # type: ignore
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.deps import get_db
from src import crypto


@pytest.fixture
def client(mock_con, monkeypatch):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: mock_con
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-token")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-para-tests-1234567890")
    # Clave válida de Fernet para los tests
    monkeypatch.setenv("PIN_ENCRYPTION_KEY", "9NacOSCnT6hF90Gda_OjLp-DI9bYYPvCNAEv1qjT-_I=")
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


# ── Envío de emails (lee de BD y descifra) ────────────
def test_send_email_one_dry_run(client, mock_cur):
    # Simulamos que la BD devuelve 1 fila para el usuario solicitado
    pin_enc = crypto.encrypt_pin("1234")
    mock_cur.fetchall.return_value = [
        ("analopez", "Ana López", "ana@x.com", "ABCD-EF23", pin_enc),
    ]
    
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 1


def test_send_email_bd_vacia(client, mock_cur):
    # Simulamos que la BD no tiene filas (reemplaza al antiguo test del CSV)
    mock_cur.fetchall.return_value = []
    
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "all", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 0
    assert r.json()["message"] == "Nada que enviar"


def test_send_email_mode_invalido_400(client):
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "inventado", "dry_run": True})
    assert r.status_code == 400


def test_send_email_one_sin_usuario_400(client):
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "dry_run": True})
    assert r.status_code == 400


def test_send_email_all_dry_run(client, mock_cur):
    # Simulamos que la BD devuelve 2 filas
    mock_cur.fetchall.return_value = [
        ("analopez", "Ana", "ana@x.com", "ABCD-EF23", crypto.encrypt_pin("1234")),
        ("luisp", "Luis", "luis@x.com", "GHJK-LM45", crypto.encrypt_pin("5678")),
    ]
    
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "all", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 2


def test_send_email_one_usa_pin_de_bd(client, mock_cur):
    pin_enc = crypto.encrypt_pin("1234")
    mock_cur.fetchall.return_value = [
        ("analopez", "Ana", "ana@x.com", "ABCD-EF23", pin_enc),
    ]
    r = client.post("/api/admin/emails/send",
                    headers=_admin_headers(client),
                    json={"mode": "one", "usuario": "analopez", "dry_run": True})
    assert r.status_code == 200
    assert r.json()["sent"] == 1

# ── Procesar / Cargar desde el panel (regresión: daba "Not Found") ──
def test_data_endpoints_requieren_admin(client):
    assert client.post("/api/admin/data/process").status_code == 401
    assert client.post("/api/admin/data/load", json={"recreate": False}).status_code == 401


def test_data_process_ejecuta_data_processing(client, monkeypatch):
    from src.api.routes import admin as admin_routes
    llamadas = []
    monkeypatch.setattr(admin_routes, "_run_script",
                        lambda name, args=None, timeout=300:
                        llamadas.append((name, args)) or {"ok": True, "returncode": 0,
                                                          "stdout": "", "stderr": ""})
    r = client.post("/api/admin/data/process", headers=_admin_headers(client))
    assert r.status_code == 200 and r.json()["ok"] is True
    assert llamadas == [("data-processing.py", None)]


@pytest.mark.parametrize("recreate, esperado", [(False, []), (True, ["--recreate"])])
def test_data_load_pasa_flag_recreate(client, monkeypatch, recreate, esperado):
    from src.api.routes import admin as admin_routes
    llamadas = []
    monkeypatch.setattr(admin_routes, "_run_script",
                        lambda name, args=None, timeout=300:
                        llamadas.append((name, args)) or {"ok": True, "returncode": 0,
                                                          "stdout": "", "stderr": ""})
    r = client.post("/api/admin/data/load", json={"recreate": recreate},
                    headers=_admin_headers(client))
    assert r.status_code == 200
    assert llamadas == [("data-load.py", esperado)]


def test_data_load_sin_body_equivale_a_no_recrear(client, monkeypatch):
    from src.api.routes import admin as admin_routes
    llamadas = []
    monkeypatch.setattr(admin_routes, "_run_script",
                        lambda name, args=None, timeout=300:
                        llamadas.append(args) or {"ok": True, "returncode": 0,
                                                  "stdout": "", "stderr": ""})
    client.post("/api/admin/data/load", headers=_admin_headers(client))
    assert llamadas == [[]]


def test_run_script_rechaza_ejecucion_simultanea(client):
    from src.api.routes import admin as admin_routes
    with admin_routes._data_lock:           # simula un proceso en curso
        r = client.post("/api/admin/data/process", headers=_admin_headers(client))
    assert r.status_code == 409


def test_run_script_devuelve_stdout_y_codigo(monkeypatch, tmp_path):
    """
    Ejecuta scripts *falsos* en un directorio temporal. No toca data-processing.py:
    ese script lee tu .env (FILE_ID), descarga la hoja real y escribe credenciales,
    y un monkeypatch en este proceso no llega al subproceso.
    """
    from src.api.routes import admin as admin_routes

    (tmp_path / "falla.py").write_text(
        "import sys\nprint('salida ok')\n"
        "print('detalle del error', file=sys.stderr)\nsys.exit(3)\n",
        encoding="utf-8")
    (tmp_path / "bien.py").write_text("print('hecho')\n", encoding="utf-8")
    monkeypatch.setattr(admin_routes, "_find_project_root", lambda: tmp_path)

    res = admin_routes._run_script("falla.py", timeout=30)
    assert set(res) == {"ok", "returncode", "stdout", "stderr"}
    assert res["ok"] is False and res["returncode"] == 3
    assert res["stdout"].strip() == "salida ok"
    assert res["stderr"].strip() == "detalle del error"

    res = admin_routes._run_script("bien.py", timeout=30)
    assert res["ok"] is True and res["returncode"] == 0
    assert "hecho" in res["stdout"]


def test_run_script_timeout_devuelve_504(monkeypatch, tmp_path):
    from fastapi import HTTPException
    from src.api.routes import admin as admin_routes

    (tmp_path / "lento.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    monkeypatch.setattr(admin_routes, "_find_project_root", lambda: tmp_path)
    with pytest.raises(HTTPException) as exc:
        admin_routes._run_script("lento.py", timeout=1)
    assert exc.value.status_code == 504


def test_run_script_inexistente_devuelve_500(monkeypatch, tmp_path):
    from fastapi import HTTPException
    from src.api.routes import admin as admin_routes

    monkeypatch.setattr(admin_routes, "_find_project_root", lambda: tmp_path)
    with pytest.raises(HTTPException) as exc:
        admin_routes._run_script("no_existe.py")
    assert exc.value.status_code == 500


# ── Alta de participantes ─────────────────────────────
def test_upload_csv_acepta_bom_de_excel(client, monkeypatch):
    from src import admin as admin_mod
    capturado = {}
    monkeypatch.setattr(admin_mod, "add_participants",
                        lambda con, rows: capturado.setdefault("rows", rows)
                        and {"insertados": len(rows), "omitidos": 0})
    csv = ("\ufeffusuario,nombre,email\nana,Ana,ana@x.com\n").encode("utf-8")
    r = client.post("/api/admin/participants/upload-csv",
                    headers=_admin_headers(client),
                    files={"file": ("p.csv", csv, "text/csv")})
    assert r.status_code == 200
    assert capturado["rows"][0]["usuario"] == "ana"   # sin BOM pegado al encabezado


def test_upload_csv_vacio_da_400(client):
    r = client.post("/api/admin/participants/upload-csv",
                    headers=_admin_headers(client),
                    files={"file": ("p.csv", b"usuario,nombre,email\n", "text/csv")})
    assert r.status_code == 400


def test_upload_json_inserta(client, monkeypatch):
    from src import admin as admin_mod
    monkeypatch.setattr(admin_mod, "add_participants",
                        lambda con, rows: {"insertados": len(rows), "omitidos": 0})
    r = client.post("/api/admin/participants/upload", headers=_admin_headers(client),
                    json={"participantes": [{"usuario": "a", "nombre": "A", "email": "a@x.com"}]})
    assert r.json() == {"insertados": 1, "omitidos": 0}
