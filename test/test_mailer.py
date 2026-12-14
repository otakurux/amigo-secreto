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
