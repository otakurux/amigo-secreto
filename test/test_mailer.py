"""Tests del módulo de envío de credenciales."""
import pytest
from unittest.mock import MagicMock
from src import mailer


# ── Plantillas ──────────────────────────────────────────────────
def test_render_email_contiene_datos():
    html = mailer.render_credentials_email(
        nombre="Ana López", usuario="analopez",
        codigo="ABCD-EF23", pin="1234",
    )
    for s in ["Ana López", "analopez", "ABCD-EF23", "1234"]:
        assert s in html


def test_render_text_contiene_datos():
    txt = mailer.render_credentials_text("Ana", "ana", "AA-11", "0000")
    for s in ["ana", "AA-11", "0000"]:
        assert s in txt


# ── Envío individual ────────────────────────────────────────────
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


# ── Envío masivo ────────────────────────────────────────────────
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

def test_render_email_tiene_botones_copiar():
    html = mailer.render_credentials_email(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    assert "copiar" in html.lower()
    assert "onclick" in html
    assert "navigator.clipboard" in html


def test_render_email_contiene_valores_para_copiar():
    html = mailer.render_credentials_email(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    # Los valores deben estar en el HTML (para que el botón pueda copiarlos)
    assert "analopez" in html
    assert "ABCD-EF23" in html
    assert "1234" in html


def test_render_email_es_html_compatible():
    html = mailer.render_credentials_email(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    # Verificaciones básicas de email-safe
    assert "<!DOCTYPE html>" in html
    assert "role=\"presentation\"" in html
    assert "bgcolor=" in html  # fallback para clientes que ignoran CSS
    assert "<table" in html    # layout table-based


def test_render_text_estructura_legible():
    txt = mailer.render_credentials_text(
        nombre="Ana", usuario="analopez", codigo="ABCD-EF23", pin="1234",
    )
    assert "Usuario" in txt
    assert "Código" in txt
    assert "PIN" in txt
    assert "analopez" in txt