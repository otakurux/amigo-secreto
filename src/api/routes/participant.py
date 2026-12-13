"""Endpoints del participante autenticado."""

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import get_db, get_current_participant

from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/api/me", tags=["participant"])


@router.get("/assignment")
def my_assignment(
    con=Depends(get_db),
    current=Depends(get_current_participant),
):
    usuario = current["usuario"]

    row = con.execute(
        "SELECT asignado_a FROM participantes WHERE usuario=?", (usuario,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Participante no encontrado")
    if not row["asignado_a"]:
        raise HTTPException(409, "El sorteo aún no se ha ejecutado")

    amigo = con.execute(
        "SELECT nombre, steam_usuario, steam_perfil, steam_wishlist, "
        "       generos, no_recibir "
        "FROM participantes WHERE usuario=?",
        (row["asignado_a"],),
    ).fetchone()
    if not amigo:
        raise HTTPException(500, "Datos del amigo secreto inconsistentes")

    return {
        "amigo_secreto": {
            "nombre":         amigo["nombre"],
            "steam_usuario":  amigo["steam_usuario"],
            "steam_perfil":   amigo["steam_perfil"],
            "steam_wishlist": amigo["steam_wishlist"],
            "generos":        amigo["generos"],
            "no_recibir":     amigo["no_recibir"],
        }
    }


@router.get("/credentials-page", response_class=HTMLResponse)
def credentials_page():
    """Página con botones de copiar reales (abierta desde el correo)."""
    return """
<!DOCTYPE html>
<html lang="es"><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mis credenciales · Amigo Secreto</title>
<link rel="stylesheet" href="/static/css/style.css">
</head><body class="page-login" style="display:block;padding:40px 20px;">
<main class="auth-card glass" style="margin:0 auto;max-width:480px;">
  <div style="text-align:center;font-size:44px;color:#CE1A1E;margin-bottom:10px;">◆</div>
  <h1 class="login-card-title" style="text-align:center;">Mis credenciales</h1>
  <p class="login-card-sub" style="text-align:center;">
    Pega estos datos en la pantalla de login
  </p>
  <div style="margin:24px 0;">
    <label class="field-label">Usuario</label>
    <div style="display:flex;gap:10px;">
      <input id="v-usuario" readonly style="flex:1;background:rgba(8,25,25,0.55);
        border:1px solid rgba(131,127,120,0.2);border-radius:18px;
        color:#fff;padding:14px 18px;font-family:monospace;font-size:16px;">
      <button class="btn btn-primary btn-sm" onclick="copyVal('v-usuario',this)">
        📋 Copiar</button>
    </div>
  </div>
  <div style="margin:24px 0;">
    <label class="field-label">Código único</label>
    <div style="display:flex;gap:10px;">
      <input id="v-codigo" readonly style="flex:1;background:rgba(8,25,25,0.55);
        border:1px solid rgba(131,127,120,0.2);border-radius:18px;
        color:#fff;padding:14px 18px;font-family:monospace;font-size:16px;">
      <button class="btn btn-primary btn-sm" onclick="copyVal('v-codigo',this)">
        📋 Copiar</button>
    </div>
  </div>
  <div style="margin:24px 0;">
    <label class="field-label">PIN</label>
    <div style="display:flex;gap:10px;">
      <input id="v-pin" readonly style="flex:1;background:rgba(8,25,25,0.55);
        border:1px solid rgba(131,127,120,0.2);border-radius:18px;
        color:#fff;padding:14px 18px;font-family:monospace;font-size:16px;">
      <button class="btn btn-primary btn-sm" onclick="copyVal('v-pin',this)">
        📋 Copiar</button>
    </div>
  </div>
  <a href="/" class="btn btn-primary btn-block">Ir al login</a>
</main>
<script>
function copyVal(id, btn) {
  const v = document.getElementById(id).value;
  const orig = btn.textContent;
  const ok = () => { btn.textContent = '✓ Copiado'; setTimeout(()=>btn.textContent=orig,1800); };
  if (navigator.clipboard) navigator.clipboard.writeText(v).then(ok);
  else { const t=document.createElement('textarea'); t.value=v; document.body.appendChild(t); t.select(); document.execCommand('copy'); document.body.removeChild(t); ok(); }
}
// Leer valores de query string (?u=...&c=...&p=...)
const q = new URLSearchParams(location.search);
document.getElementById('v-usuario').value = q.get('u') || '—';
document.getElementById('v-codigo').value  = q.get('c') || '—';
document.getElementById('v-pin').value     = q.get('p') || '—';
</script>
</body></html>
"""