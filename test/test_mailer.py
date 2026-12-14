"""Tests de src/mailer.py — sin BD real ni SMTP real."""

import pytest # type: ignore
from unittest.mock import MagicMock
from src import mailer


# ── Plantillas ────────────────────────────────────────
def test_render_email_contiene_datos():
    html = mailer.render_credentials_email(
        nombre="Ana López", usuario="analopez",
        codigo="ABCD-EF23", pin="1234",
    )
    for s in ["Ana López", "analopez", "ABCD-EF23", "1234"]:
        assert s in html


def test_render_email_es_html_compatible():
    html = mailer.render_credentials_email(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    assert "<!DOCTYPE html>" in html
    assert 'role="presentation"' in html
    assert "bgcolor=" in html
    assert "<table" in html


def test_render_text_contiene_datos():
    txt = mailer.render_credentials_text("Ana", "ana", "AA-11", "0000")
    for s in ["ana", "AA-11", "0000"]:
        assert s in txt


def test_render_text_estructura_legible():
    txt = mailer.render_credentials_text(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    assert "Usuario" in txt
    assert "Código" in txt
    assert "PIN" in txt
    assert "analopez" in txt


# ── Envío individual ──────────────────────────────────
def test_send_email_exito(mocker, smtp_config):
    mock_smtp = mocker.patch("smtplib.SMTP")
    server = MagicMock()
    mock_smtp.return_value.__enter__.return_value = server

    ok = mailer.send_credentials_email(
        smtp_config=smtp_config, to_email="ana@x.com",
        nombre="Ana", usuario="ana", codigo="AA-11", pin="0000",
    )
    assert ok is True
    server.login.assert_called_once()
    server.send_message.assert_called_once()


def test_send_email_dry_run_no_llama_smtp(mocker, smtp_config):
    mock_smtp = mocker.patch("smtplib.SMTP")
    ok = mailer.send_credentials_email(
        smtp_config=smtp_config, to_email="ana@x.com",
        nombre="Ana", usuario="ana", codigo="AA-11", pin="0000",
        dry_run=True,
    )
    assert ok is True
    mock_smtp.assert_not_called()


def test_send_email_error_smtp(mocker, smtp_config):
    mocker.patch("smtplib.SMTP", side_effect=Exception("down"))
    ok = mailer.send_credentials_email(
        smtp_config=smtp_config, to_email="ana@x.com",
        nombre="Ana", usuario="ana", codigo="AA-11", pin="0000",
    )
    assert ok is False


def test_send_email_sin_host():
    ok = mailer.send_credentials_email(
        smtp_config={"host": "", "port": 0, "from": "x@x"},
        to_email="ana@x.com", nombre="Ana", usuario="ana",
        codigo="AA-11", pin="0000",
    )
    assert ok is False


# ── Envío masivo ──────────────────────────────────────
def test_send_all_dry_run(smtp_config, sample_df):
    r = mailer.send_all(smtp_config, sample_df, dry_run=True)
    assert len(r) == 3
    assert (r["status"] == "dry_run").all()


def test_send_all_omite_email_vacio(smtp_config, sample_df):
    sample_df.loc[0, "email"] = ""
    r = mailer.send_all(smtp_config, sample_df, dry_run=True)
    assert r.loc[0, "status"] == "skipped"


def test_send_all_omite_email_invalido(smtp_config, sample_df):
    sample_df.loc[1, "email"] = "no-es-email"
    r = mailer.send_all(smtp_config, sample_df, dry_run=True)
    assert r.loc[1, "status"] == "skipped"


def test_send_all_respeta_limit(smtp_config, sample_df):
    r = mailer.send_all(smtp_config, sample_df, dry_run=True, limit=2)
    assert len(r) == 2


def test_send_all_registra_fallos(mocker, smtp_config, sample_df):
    mocker.patch("smtplib.SMTP", side_effect=Exception("smtp caído"))
    r = mailer.send_all(smtp_config, sample_df, dry_run=False)
    assert (r["status"] == "failed").all()

# ── Remitente, errores visibles y corte por fallo de conexión ──
import smtplib
import pandas as pd


@pytest.mark.parametrize("raw", ["Amigo Secreto <yo@gmail.com>", "yo@gmail.com"])
def test_remitente_acepta_ambos_formatos(mocker, smtp_config, raw):
    mock_smtp = mocker.patch("smtplib.SMTP")
    server = mock_smtp.return_value.__enter__.return_value
    cfg = {**smtp_config, "from": raw}
    assert mailer.send_credentials_email(cfg, "d@x.com", "Ana", "ana", "ABCD-EFGH", "1234")
    msg = server.send_message.call_args[0][0]
    assert msg["From"].count("<") == 1 and "yo@gmail.com" in msg["From"]
    assert server.send_message.call_args[1]["from_addr"] == "yo@gmail.com"


def test_remitente_sin_direccion_falla_con_mensaje(smtp_config):
    ok, err, _ = mailer._try_send({**smtp_config, "from": "Sin correo"},
                                  "d@x.com", "Ana", "ana", "C", "1")
    assert ok is False and "SMTP_FROM" in err


def test_puerto_465_usa_ssl_implicito(mocker, smtp_config):
    ssl_cls = mocker.patch("smtplib.SMTP_SSL")
    plain_cls = mocker.patch("smtplib.SMTP")
    server = ssl_cls.return_value.__enter__.return_value
    assert mailer.send_credentials_email({**smtp_config, "port": 465},
                                         "d@x.com", "Ana", "ana", "C", "1")
    assert ssl_cls.called and not plain_cls.called
    assert not server.starttls.called          # ya va cifrado desde el inicio


def test_error_de_autenticacion_es_explicito(mocker, smtp_config):
    mocker.patch("smtplib.SMTP", side_effect=smtplib.SMTPAuthenticationError(535, b"bad creds"))
    ok, err, is_conn = mailer._try_send(smtp_config, "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and not is_conn
    assert "535" in err and "contraseña de aplicación" in err


def test_error_de_conexion_menciona_bloqueo_de_puertos(mocker, smtp_config):
    mocker.patch("smtplib.SMTP", side_effect=TimeoutError("timed out"))
    ok, err, is_conn = mailer._try_send(smtp_config, "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and is_conn
    assert "timed out" in err and "Render" in err and str(smtp_config["port"]) in err


def test_send_all_expone_el_error_real_y_corta_tras_fallo_de_conexion(mocker, smtp_config, sample_df):
    smtp = mocker.patch("smtplib.SMTP", side_effect=TimeoutError("timed out"))
    res = mailer.send_all(smtp_config, sample_df)
    assert smtp.call_count == 1                      # no espera 15 s por cada participante
    assert (res["status"] == "failed").all() and len(res) == len(sample_df)
    assert all("timed out" in e for e in res["error"])
    assert res["error"].iloc[1].startswith("No se intentó")


def test_send_all_sigue_si_el_fallo_es_de_un_destinatario(mocker, smtp_config, sample_df):
    smtp = mocker.patch("smtplib.SMTP")
    server = smtp.return_value.__enter__.return_value
    server.send_message.side_effect = [None,
        smtplib.SMTPRecipientsRefused({"x@x.com": (550, b"no such user")}), None]
    res = mailer.send_all(smtp_config, sample_df)
    assert list(res["status"]) == ["sent", "failed", "sent"]
    assert smtp.call_count == 3


# ── Transporte Brevo (API HTTPS, puerto 443) ───────────
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


@pytest.fixture
def fake_brevo(monkeypatch):
    """Servidor HTTP local que imita POST /v3/smtp/email de Brevo."""
    state = {"status": 201, "body": {"messageId": "<x@brevo>"}, "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("content-length", 0))
            state["requests"].append({
                "path": self.path,
                "api_key": self.headers.get("api-key"),
                "content_type": self.headers.get("content-type"),
                "json": json.loads(self.rfile.read(n)),
            })
            self.send_response(state["status"])
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(state["body"]).encode())

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(mailer, "BREVO_URL",
                        f"http://127.0.0.1:{server.server_port}/v3/smtp/email")
    yield state
    server.shutdown()


@pytest.fixture
def brevo_cfg():
    return {"host": "", "port": 587, "user": "", "password": "",
            "from": "Amigo Secreto <yo@gmail.com>", "use_tls": True,
            "brevo_api_key": "xkeysib-test"}


def test_brevo_envia_con_el_formato_de_la_api(fake_brevo, brevo_cfg, mocker):
    smtp = mocker.patch("smtplib.SMTP")                     # no debe usarse SMTP
    ok = mailer.send_credentials_email(brevo_cfg, "dest@x.com", "Ana", "ana", "ABCD-EFGH", "1234")
    assert ok and not smtp.called
    req = fake_brevo["requests"][0]
    assert req["path"] == "/v3/smtp/email"
    assert req["api_key"] == "xkeysib-test" and req["content_type"] == "application/json"
    body = req["json"]
    assert body["sender"] == {"name": "Amigo Secreto", "email": "yo@gmail.com"}
    assert body["to"] == [{"email": "dest@x.com", "name": "Ana"}]
    assert "Amigo Secreto" in body["subject"]
    assert "ABCD-EFGH" in body["htmlContent"] and "1234" in body["htmlContent"]


def test_brevo_api_key_invalida_explica_la_causa(fake_brevo, brevo_cfg):
    fake_brevo.update(status=401, body={"code": "unauthorized", "message": "Key not found"})
    ok, err, is_conn = mailer._try_send(brevo_cfg, "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and not is_conn and "401" in err and "BREVO_API_KEY" in err


def test_brevo_remitente_no_verificado_explica_la_causa(fake_brevo, brevo_cfg):
    fake_brevo.update(status=400, body={"code": "invalid_parameter",
                                        "message": "Sender is not valid or inactive"})
    ok, err, is_conn = mailer._try_send(brevo_cfg, "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and not is_conn and "yo@gmail.com" in err and "Senders" in err


def test_brevo_sin_conexion_se_marca_como_error_de_conexion(brevo_cfg, monkeypatch):
    monkeypatch.setattr(mailer, "BREVO_URL", "http://127.0.0.1:9/v3/smtp/email")  # puerto cerrado
    ok, err, is_conn = mailer._try_send(brevo_cfg, "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and is_conn and "api.brevo.com" in err


def test_brevo_send_all_continua_si_falla_un_destinatario(fake_brevo, brevo_cfg, sample_df):
    fake_brevo.update(status=201)
    res = mailer.send_all(brevo_cfg, sample_df)
    assert list(res["status"]) == ["sent"] * len(sample_df)
    assert len(fake_brevo["requests"]) == len(sample_df)


def test_sin_host_ni_brevo_pide_configurar(smtp_config):
    ok, err, _ = mailer._try_send({**smtp_config, "host": "", "brevo_api_key": ""},
                                  "d@x.com", "Ana", "ana", "C", "1")
    assert not ok and "SMTP_HOST" in err and "BREVO_API_KEY" in err


def test_config_lee_brevo_api_key(monkeypatch):
    from src import config
    monkeypatch.setenv("BREVO_API_KEY", "  xkeysib-abc  ")
    assert config.get_smtp_config()["brevo_api_key"] == "xkeysib-abc"
    monkeypatch.delenv("BREVO_API_KEY")
    assert config.get_smtp_config()["brevo_api_key"] == ""
