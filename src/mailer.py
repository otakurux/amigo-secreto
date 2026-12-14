"""
src/mailer.py
Envío de credenciales por email — template dark premium.

Diseño:
  · Fondo #081919 con tarjeta glass #223330
  · Header con logo ◆ + AMIGO SECRETO
  · Credenciales visibles en monospace (sin botones de copiar)
  · CTA rojo → app_url
  · Aviso de confidencialidad
  · URL de respaldo

Sin JavaScript embebido (Gmail y otros clientes lo eliminan).
El usuario selecciona manualmente el valor que necesite.
"""

import json
import smtplib
import ssl
import urllib.error
import urllib.request
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, parseaddr
from html import escape as h_escape

import pandas as pd


# ──────────────────────────────────────────────────────────────
# Template HTML del correo
# ──────────────────────────────────────────────────────────────
def render_credentials_email(nombre: str, usuario: str, codigo: str, pin: str,
                             app_url: str = "http://localhost:8000") -> str:
    """
    HTML del correo con credenciales.
    Sin botones de copiar, sin selección automática, sin tips.
    Solo texto visible + CTA de login + URL de respaldo.
    """

    h_nombre   = h_escape(nombre)
    h_usuario  = h_escape(usuario)
    h_codigo   = h_escape(codigo)
    h_pin      = h_escape(pin)
    h_app      = h_escape(app_url, quote=True)
    h_app_txt  = h_escape(f"{app_url}/")

    def row(label: str, value: str) -> str:
        return f"""
        <tr>
          <td style="padding:18px 24px;border-bottom:1px solid rgba(131,127,120,0.15);">
            <div style="font-size:10px;font-weight:700;letter-spacing:0.2em;
                        text-transform:uppercase;color:#837F78;margin-bottom:8px;
                        font-family:Arial,sans-serif;">{label}</div>
            <div style="font-family:'Courier New',Consolas,monospace;
                        font-size:24px;color:#ffffff;font-weight:700;
                        letter-spacing:0.04em;line-height:1.3;
                        background-color:rgba(8,25,25,0.55);
                        padding:10px 14px;border-radius:10px;
                        border:1px dashed rgba(206,26,30,0.35);
                        display:block;text-align:center;">{value}</div>
          </td>
        </tr>
        """

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="dark light">
  <meta name="supported-color-schemes" content="dark light">
  <title>Tus credenciales · Amigo Secreto</title>
</head>
<body style="margin:0;padding:0;background-color:#081919;font-family:Arial,Helvetica,sans-serif;">
  <table role="presentation" cellpadding="0" cellspacing="0" border="0"
         width="100%" bgcolor="#081919"
         style="background-color:#081919;border-collapse:collapse;">
    <tr>
      <td align="center" style="padding:40px 16px;">

        <table role="presentation" cellpadding="0" cellspacing="0" border="0"
               width="100%" style="max-width:600px;border-collapse:collapse;">

          <!-- Header -->
          <tr>
            <td align="center" style="padding:0 0 28px;">
              <div style="font-size:44px;line-height:1;color:#CE1A1E;
                          filter:drop-shadow(0 0 12px rgba(206,26,30,0.5));">◆</div>
              <div style="font-family:Arial,sans-serif;font-size:13px;font-weight:700;
                          letter-spacing:0.4em;color:#837F78;text-transform:uppercase;
                          margin-top:10px;">Amigo Secreto</div>
            </td>
          </tr>

          <!-- Tarjeta -->
          <tr>
            <td bgcolor="#223330"
                style="background-color:#223330;border-radius:24px;
                       border:1px solid rgba(131,127,120,0.2);
                       box-shadow:0 8px 32px rgba(8,25,25,0.6);padding:0;">

              <table role="presentation" cellpadding="0" cellspacing="0" border="0"
                     width="100%" style="border-collapse:collapse;">
                <!-- Saludo -->
                <tr>
                  <td style="padding:36px 32px 20px;">
                    <p style="margin:0 0 6px;font-size:11px;font-weight:700;
                              letter-spacing:0.2em;text-transform:uppercase;
                              color:#CE1A1E;">Bienvenido/a al evento</p>
                    <h1 style="margin:0 0 14px;font-family:Arial,sans-serif;
                               font-size:26px;font-weight:800;color:#ffffff;
                               line-height:1.25;">
                      ¡Hola, {h_nombre}! 🎁
                    </h1>
                    <p style="margin:0;font-size:15px;color:#b8b3aa;line-height:1.65;">
                      Ya eres parte del <strong style="color:#ffffff;">
                      Amigo Secreto · Steam Edition</strong>.
                      Aquí tienes tus credenciales de acceso.
                    </p>
                  </td>
                </tr>

                <!-- Credenciales -->
                <tr>
                  <td style="padding:0 32px;">
                    <table role="presentation" cellpadding="0" cellspacing="0"
                           border="0" width="100%"
                           bgcolor="#0d2020"
                           style="background-color:#0d2020;border-radius:16px;
                                  border:1px solid rgba(131,127,120,0.2);
                                  border-collapse:collapse;overflow:hidden;">
                      {row("Usuario", h_usuario)}
                      {row("Código único", h_codigo)}
                      {row("PIN", h_pin)}
                    </table>
                  </td>
                </tr>

                <!-- CTA -->
                <tr>
                  <td align="center" style="padding:28px 32px 0;">
                    <a href="{h_app}" target="_blank"
                       style="display:inline-block;padding:16px 34px;
                              background-color:#CE1A1E;color:#ffffff;
                              text-decoration:none;border-radius:999px;
                              font-size:15px;font-weight:700;
                              font-family:Arial,sans-serif;
                              border:1px solid #ff2a30;
                              box-shadow:0 6px 24px rgba(101,6,14,0.6);">
                      🔐 &nbsp; Iniciar sesión
                    </a>
                  </td>
                </tr>

                <!-- Aviso -->
                <tr>
                  <td style="padding:28px 32px 30px;">
                    <table role="presentation" cellpadding="0" cellspacing="0"
                           border="0" width="100%"
                           bgcolor="#1a1715"
                           style="background-color:#1a1715;border-radius:12px;
                                  border:1px solid rgba(206,26,30,0.3);
                                  border-collapse:collapse;">
                      <tr>
                        <td style="padding:14px 18px;">
                          <p style="margin:0;font-size:13px;color:#fcd34d;
                                    line-height:1.6;">
                            <strong>⚠️ Confidencial</strong> ·
                            No compartas este correo. Si alguien más lo ve,
                            podría conocer a quién le regalas.
                          </p>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>

                <!-- URL visible -->
                <tr>
                  <td style="padding:0 32px 32px;border-top:1px solid rgba(131,127,120,0.15);">
                    <p style="margin:20px 0 0;font-size:12px;color:#837F78;
                              line-height:1.6;text-align:center;">
                      Si el botón no funciona, copia esta URL:<br>
                      <a href="{h_app}" style="color:#CE1A1E;
                                                text-decoration:none;
                                                word-break:break-all;">
                        {h_app_txt}
                      </a>
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td align="center" style="padding:32px 16px 12px;">
              <p style="margin:0 0 8px;font-size:11px;font-weight:700;
                        letter-spacing:0.35em;text-transform:uppercase;
                        color:#4D524B;">
                Amigo Secreto · Steam Edition
              </p>
              <p style="margin:0;font-size:11px;color:#4D524B;">
                Este es un mensaje automático. No respondas a este correo.
              </p>
            </td>
          </tr>
        </table>

      </td>
    </tr>
  </table>
</body>
</html>
"""


# ──────────────────────────────────────────────────────────────
# Versión texto plano (para clientes sin HTML)
# ──────────────────────────────────────────────────────────────
def render_credentials_text(nombre: str, usuario: str, codigo: str, pin: str,
                            app_url: str = "http://localhost:8000") -> str:
    """Versión texto plano — limpia, sin menciones a copiar/pegar."""
    return (
        f"Hola {nombre},\n\n"
        f"¡Bienvenido/a al Amigo Secreto · Steam Edition!\n\n"
        f"Estas son tus credenciales de acceso. Guárdalas.\n\n"
        f"┌──────────────────────────────┐\n"
        f"│  Usuario : {usuario:<16} │\n"
        f"│  Código  : {codigo:<16} │\n"
        f"│  PIN     : {pin:<16} │\n"
        f"└──────────────────────────────┘\n\n"
        f"Consulta tu amigo secreto en:\n"
        f"  {app_url}/\n\n"
        f"⚠️  No compartas este mensaje. Si alguien más lo ve,\n"
        f"    podría conocer a quién le regalas.\n\n"
        f"— El equipo del Amigo Secreto\n"
    )


# ──────────────────────────────────────────────────────────────
# Envío individual
# ──────────────────────────────────────────────────────────────
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _send_via_brevo(api_key: str, from_name: str, from_addr: str, to_email: str,
                    nombre: str, subject: str, html: str,
                    timeout: int = 15) -> tuple[bool, str, bool]:
    """
    Envía por la API HTTPS de Brevo. Sale por el puerto 443, así que funciona en
    hostings que bloquean SMTP (p. ej. Render gratis). Devuelve (ok, error, error_de_conexión).
    """
    payload = {
        "sender": {"name": from_name, "email": from_addr},
        "to": [{"email": to_email, "name": nombre}],
        "subject": subject,
        "htmlContent": html,
    }
    req = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"api-key": api_key, "accept": "application/json",
                 "content-type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return True, "", False
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detalle = ""
        if e.code in (401, 403):
            msg = (f"Brevo rechazó la API key ({e.code}). Revisa BREVO_API_KEY: debe ser "
                   "una API key v3 ('xkeysib-…'), no la clave SMTP.")
        elif e.code == 400 and "sender" in detalle.lower():
            msg = (f"Brevo rechazó el remitente ({detalle}). Verifica {from_addr} en "
                   "Brevo → Senders, domains & dedicated IPs, y usa esa misma dirección en SMTP_FROM.")
        elif e.code == 429:
            msg = "Brevo: límite de envíos alcanzado (429). Espera o revisa tu cupo diario."
        else:
            msg = f"Brevo respondió {e.code}: {detalle or e.reason}"
        return False, msg, False
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        return False, f"No se pudo conectar a api.brevo.com ({reason}).", True


def _split_sender(raw: str) -> tuple[str, str]:
    """
    Acepta SMTP_FROM como 'correo@x.com' o como 'Nombre <correo@x.com>'.
    (Antes se envolvía el valor completo en formataddr y, con el segundo formato,
    el encabezado quedaba 'Nombre <Nombre <correo>>' y el remitente del sobre vacío.)
    """
    name, addr = parseaddr(raw or "")
    return (name or "Amigo Secreto"), addr


def _describe_error(exc: Exception, host: str, port) -> tuple[str, bool]:
    """Devuelve (mensaje legible, es_error_de_conexión)."""
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return (f"Autenticación rechazada por {host} ({exc.smtp_code}). "
                "Revisa SMTP_USER/SMTP_PASSWORD; en Gmail hace falta una "
                "'contraseña de aplicación', no la contraseña normal.", False)
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return (f"Remitente rechazado ({exc.smtp_code}): revisa SMTP_FROM; "
                "debe ser la cuenta con la que inicias sesión.", False)
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "El servidor rechazó el correo del destinatario.", False
    if isinstance(exc, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError)):
        return (f"El servidor {host}:{port} cortó la conexión ({exc}).", True)
    if isinstance(exc, ssl.SSLError):
        return (f"Error TLS con {host}:{port} ({exc}). ¿Puerto 465 = SSL, "
                "587 = STARTTLS?", True)
    if isinstance(exc, OSError):   # incluye TimeoutError, ConnectionRefused, gaierror
        return (f"No se pudo conectar a {host}:{port} ({exc or type(exc).__name__}). "
                "Se probaron todas las direcciones del servidor (IPv4 e IPv6) y ninguna "
                "conectó; el error mostrado es el de la última. Causas habituales: el "
                "hosting bloquea los puertos SMTP (Render gratis bloquea 25/465/587; "
                "alternativa: BREVO_API_KEY), o host/puerto incorrectos.", True)
    return f"{type(exc).__name__}: {exc}", False


def _try_send(smtp_config: dict, to_email: str, nombre: str, usuario: str,
              codigo: str, pin: str, dry_run: bool = False,
              app_url: str = "http://localhost:8000") -> tuple[bool, str, bool]:
    """Devuelve (ok, error, error_de_conexión)."""
    if dry_run:
        print(f"[DRY-RUN] → {to_email} | usuario={usuario} codigo={codigo} pin={pin}")
        return True, "", False

    from_name, from_addr = _split_sender(smtp_config.get("from", ""))
    if "@" not in from_addr:
        return False, "SMTP_FROM inválido: no contiene una dirección de correo", True

    subject = "🎁 Tus credenciales del Amigo Secreto"
    brevo_key = smtp_config.get("brevo_api_key", "")

    if brevo_key:
        ok, error, is_conn = _send_via_brevo(
            brevo_key, from_name, from_addr, to_email, nombre, subject,
            render_credentials_email(nombre, usuario, codigo, pin, app_url))
        if not ok:
            print(f"❌ Error enviando a {to_email}: {error}")
        return ok, error, is_conn

    if not smtp_config.get("host"):
        print("❌ SMTP no configurado")
        return False, "Falta configurar el envío: define SMTP_HOST o BREVO_API_KEY", True

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = formataddr((from_name, from_addr))
    msg["To"]      = to_email
    msg["Reply-To"] = formataddr((from_name, from_addr))

    msg.attach(MIMEText(
        render_credentials_text(nombre, usuario, codigo, pin, app_url), "plain"))
    msg.attach(MIMEText(
        render_credentials_email(nombre, usuario, codigo, pin, app_url), "html"))

    host, port = smtp_config["host"], smtp_config["port"]
    try:
        ctx = ssl.create_default_context()
        if int(port) == 465:       # SSL implícito
            server_cm = smtplib.SMTP_SSL(host, port, timeout=15, context=ctx)
        else:
            server_cm = smtplib.SMTP(host, port, timeout=15)
        with server_cm as server:
            if int(port) != 465 and smtp_config.get("use_tls", True):
                server.starttls(context=ctx)
            if smtp_config.get("user"):
                server.login(smtp_config["user"], smtp_config["password"])
            server.send_message(msg, from_addr=from_addr)
        return True, "", False
    except Exception as e:
        error, is_conn = _describe_error(e, host, port)
        print(f"❌ Error enviando a {to_email}: {error}")
        return False, error, is_conn


def send_credentials_email(smtp_config: dict, to_email: str, nombre: str,
                           usuario: str, codigo: str, pin: str,
                           dry_run: bool = False,
                           app_url: str = "http://localhost:8000") -> bool:
    ok, _, _ = _try_send(smtp_config, to_email, nombre, usuario, codigo, pin,
                         dry_run=dry_run, app_url=app_url)
    return ok


# ──────────────────────────────────────────────────────────────
# Envío masivo
# ──────────────────────────────────────────────────────────────
def send_all(smtp_config: dict, df: pd.DataFrame,
             dry_run: bool = False,
             app_url: str = "http://localhost:8000",
             limit: int | None = None) -> pd.DataFrame:
    results = []
    df_iter = df.head(limit) if limit else df
    conn_error = ""   # si falla la conexión, no tiene sentido reintentar con cada fila

    for _, row in df_iter.iterrows():
        email   = str(row.get("email", "")).strip()
        usuario = str(row.get("usuario", "")).strip()

        if not email or "@" not in email:
            results.append({"usuario": usuario, "email": email,
                            "status": "skipped", "error": "email inválido"})
            continue

        if conn_error:
            results.append({"usuario": usuario, "email": email, "status": "failed",
                            "error": f"No se intentó (fallo de conexión previo): {conn_error}"})
            continue

        ok, error, is_conn = _try_send(
            smtp_config=smtp_config, to_email=email,
            nombre=str(row["nombre"]), usuario=usuario,
            codigo=str(row["codigo"]), pin=str(row["pin"]),
            dry_run=dry_run, app_url=app_url,
        )
        if not ok and is_conn:
            conn_error = error
        results.append({
            "usuario": usuario,
            "email":   email,
            "status":  "dry_run" if dry_run else ("sent" if ok else "failed"),
            "error":   "" if ok else error,
        })

    return pd.DataFrame(results)
