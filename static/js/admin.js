const TOKEN_KEY = "as_admin_token";

const $loginView  = document.getElementById("admin-login");
const $panelView  = document.getElementById("admin-panel");
const $loginForm  = document.getElementById("admin-login-form");
const $adminToken = document.getElementById("admin-token");
const $adminError = document.getElementById("admin-error");

const $statTotal   = document.getElementById("stat-total");
const $statEmails  = document.getElementById("stat-emails");
const $statEmailsS = document.getElementById("stat-emails-sub");
const $statAssign  = document.getElementById("stat-assign");
const $statAssignS = document.getElementById("stat-assign-sub");
const $statSorteo  = document.getElementById("stat-sorteo");
const $statSorteoS = document.getElementById("stat-sorteo-sub");
const $integrityB  = document.getElementById("integrity-badge");
const $integrityL  = document.getElementById("integrity-checks");
const $tbody       = document.getElementById("participants-body");
const $search      = document.getElementById("search");

const CSV_HEADERS = [
  "usuario", "nombre", "email", "whatsapp",
  "steam_usuario", "steam_perfil", "steam_wishlist",
  "generos", "no_recibir", "ampliacion"
];

let participantes = [];

/* ── API helpers ─────────────────────────────────── */
function authHeaders() {
  return { "Authorization": `Bearer ${sessionStorage.getItem(TOKEN_KEY)}` };
}

async function api(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const hasBody = options.body !== undefined && options.body !== null && options.body !== "";
  const headers = { ...authHeaders(), ...(options.headers || {}) };
  if (hasBody && !isFormData && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(path, { ...options, headers });

  if (res.status === 401) { logout(); throw new Error("Sesión expirada"); }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `Error ${res.status}`);
  }
  return res.json();
}

function logout() {
  sessionStorage.removeItem(TOKEN_KEY);
  $panelView.hidden = true;
  $loginView.hidden = false;
  $adminToken.value = "";
}

/* ── Login ───────────────────────────────────────── */
$loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  $adminError.hidden = true;
  const token = $adminToken.value.trim();
  if (!token) return;

  try {
    const res = await fetch("/api/auth/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
    if (!res.ok) throw new Error("Token de administrador inválido");
    const { token: jwt } = await res.json();
    sessionStorage.setItem(TOKEN_KEY, jwt);
    showPanel();
  } catch (err) {
    $adminError.textContent = err.message;
    $adminError.hidden = false;
  }
});

/* ── Vistas ──────────────────────────────────────── */
function showPanel() {
  $loginView.hidden = true;
  $panelView.hidden = false;
  refresh();
}

document.getElementById("btn-admin-logout").addEventListener("click", logout);
document.getElementById("btn-refresh").addEventListener("click", refresh);

/* ── Render ──────────────────────────────────────── */
function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" });
}

function renderStats(s) {
  $statTotal.textContent   = s.total_participantes;
  $statEmails.textContent  = s.emails_enviados;
  $statEmailsS.textContent = `${s.emails_pendientes} pendientes`;
  $statAssign.textContent  = s.asignaciones_hechas;
  $statAssignS.textContent = `${s.asignaciones_pendientes} pendientes`;
  $statSorteo.textContent  = s.sorteo_ejecutado ? "OK" : "Pendiente";
  $statSorteo.style.color  = s.sorteo_ejecutado ? "var(--success)" : "var(--warning)";
  $statSorteoS.textContent = s.sorteo_fecha ? formatDate(s.sorteo_fecha) : "—";

  const $count = document.getElementById("pending-count");
  if ($count) {
    $count.textContent = s.emails_pendientes;
    $count.classList.toggle("zero", s.emails_pendientes === 0);
  }
}

function renderIntegrity(r) {
  $integrityB.className = "badge " + (r.integridad_ok ? "badge-ok" : "badge-fail");
  $integrityB.textContent = r.integridad_ok ? "✓ Íntegro" : "✗ Con fallas";

  const labels = {
    todos_asignados:           "Todos los participantes asignados",
    sin_auto_asignacion:       "Nadie se asignó a sí mismo",
    sin_asignados_huerfanos:   "Sin destinatarios huérfanos",
    sin_receptores_duplicados: "Sin destinatarios duplicados",
  };

  $integrityL.innerHTML = "";
  for (const [key, ok] of Object.entries(r.checks)) {
    const li = document.createElement("li");
    li.className = ok ? "ok" : "fail";
    li.textContent = `${ok ? "✅" : "❌"} ${labels[key] || key}`;
    $integrityL.appendChild(li);
  }
}

function renderTable(rows) {
  if (!rows.length) {
    $tbody.innerHTML = `<tr><td colspan="6" class="table-empty">Sin participantes</td></tr>`;
    return;
  }

  $tbody.innerHTML = rows.map((p) => `
    <tr>
      <td><strong>${escapeHtml(p.usuario)}</strong></td>
      <td>${escapeHtml(p.nombre)}</td>
      <td>${escapeHtml(p.email)}</td>
      <td>${p.email_sent_at
        ? `<span class="badge badge-ok">✓ ${formatDate(p.email_sent_at)}</span>`
        : `<span class="badge badge-warn">Pendiente</span>`}</td>
      <td>${p.has_assignment
        ? `<span class="badge badge-ok">✓ Asignado</span>`
        : `<span class="badge badge-warn">Pendiente</span>`}</td>
      <td class="actions-cell">
        <button class="btn-icon btn-send-one"
                data-usuario="${escapeHtml(p.usuario)}"
                data-email="${escapeHtml(p.email)}"
                data-sent="${p.email_sent_at ? '1' : '0'}"
                title="${p.email_sent_at ? "Reenviar credenciales" : "Enviar credenciales"}">
          ${p.email_sent_at ? "↻" : "✉️"}
        </button>
        <button class="btn-icon btn-detail"
                data-usuario="${escapeHtml(p.usuario)}"
                title="Ver datos del participante">
          👁️
        </button>
        <button class="btn-icon btn-copy-cred"
                data-usuario="${escapeHtml(p.usuario)}"
                title="Copiar credenciales">
          📋
        </button>
      </td>
    </tr>
  `).join("");

  $tbody.querySelectorAll(".btn-send-one").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendOne(btn.dataset.usuario, btn.dataset.email,
              btn.dataset.sent === "1", btn);
    });
  });
  $tbody.querySelectorAll(".btn-detail").forEach((btn) => {
    btn.addEventListener("click", () => openDetail(btn.dataset.usuario));
  });
  $tbody.querySelectorAll(".btn-copy-cred").forEach((btn) => {
    btn.addEventListener("click", () => copyCredentials(btn.dataset.usuario));
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ── Carga ───────────────────────────────────────── */
async function refresh() {
  try {
    const [stats, rows, integrity] = await Promise.all([
      api("/api/admin/stats"),
      api("/api/admin/participants"),
      api("/api/admin/integrity"),
    ]);
    participantes = rows;
    renderStats(stats);
    renderIntegrity(integrity);
    applySearch();
  } catch (err) {
    console.error(err);
    toast(`Error al cargar el panel: ${err.message}`, "fail");
  }
}

$search.addEventListener("input", applySearch);

function applySearch() {
  const q = $search.value.trim().toLowerCase();
  if (!q) return renderTable(participantes);
  const filtered = participantes.filter((p) =>
    [p.usuario, p.nombre, p.email].some((v) =>
      String(v).toLowerCase().includes(q)
    )
  );
  renderTable(filtered);
}

/* ── Toast ───────────────────────────────────────── */
let toastTimer = null;
function toast(msg, kind = "ok", duration = 3500) {
  const $t = document.getElementById("toast");
  $t.textContent = msg;
  $t.className = "toast " + kind;
  $t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $t.hidden = true; }, duration);
}

/* Primer motivo de fallo devuelto por la API (si lo hay) */
function firstError(r) {
  const f = (r.results || []).find(x => x.status === "failed" && x.error);
  return f ? f.error : "";
}

/* ── Envío individual ────────────────────────────── */
async function sendOne(usuario, email, reenvio, btn) {
  const msg = reenvio
    ? `¿Reenviar credenciales a ${usuario} (${email})?`
    : `¿Enviar credenciales a ${usuario} (${email})?`;
  if (!confirm(msg)) return;

  const original = btn.textContent;
  btn.disabled = true;
  btn.textContent = "⏳";

  try {
    const r = await api("/api/admin/emails/send", {
      method: "POST",
      body: JSON.stringify({ mode: "one", usuario }),
    });

    if (r.sent > 0)        toast(`✅ Enviado a ${usuario}`, "ok");
    else if (r.failed > 0) toast(`❌ ${usuario}: ${firstError(r) || "error al enviar"}`, "fail", 12000);
    else                   toast("⚠️ Omitido (email inválido)", "warn");

    await refresh();
  } catch (err) {
    toast(`❌ ${err.message}`, "fail");
    btn.disabled = false;
    btn.textContent = original;
  }
}

/* ── Envío masivo ────────────────────────────────── */
async function sendBatch(mode) {
  const label = mode === "all"
    ? "a TODOS los participantes (incluye reenvíos)"
    : "a los FALTANTES (sin email enviado)";
  if (!confirm(`¿Enviar credenciales ${label}?`)) return;

  const $btnP = document.getElementById("btn-send-pending");
  const $btnA = document.getElementById("btn-send-all");

  $btnP.disabled = $btnA.disabled = true;
  $btnA.textContent = "⏳ Enviando…";

  try {
    const r = await api("/api/admin/emails/send", {
      method: "POST",
      body: JSON.stringify({ mode }),
    });

    if (r.sent === 0 && r.failed === 0 && r.skipped === 0) {
      toast(`ℹ️ ${r.message || "Nada que enviar"}`, "warn");
    } else {
      const parts = [`${r.sent} enviados`];
      if (r.failed) parts.push(`${r.failed} fallidos`);
      if (r.skipped) parts.push(`${r.skipped} omitidos`);
      const why = r.failed > 0 ? ` — ${firstError(r)}` : "";
      toast(`📨 ${parts.join(" · ")}${why}`, r.failed > 0 ? "warn" : "ok", r.failed > 0 ? 12000 : 5000);
    }
    await refresh();
  } catch (err) {
    toast(`❌ ${err.message}`, "fail", 6000);
  } finally {
    $btnP.disabled = $btnA.disabled = false;
    $btnA.textContent = "📨 Enviar a todos";
    await refresh();
  }
}

document.getElementById("btn-send-pending").addEventListener("click", () => sendBatch("pending"));
document.getElementById("btn-send-all").addEventListener("click", () => sendBatch("all"));

/* ── Detalle del participante ────────────────────── */
async function openDetail(usuario) {
  const $modal   = document.getElementById("detail-modal");
  const $title   = document.getElementById("detail-title");
  const $content = document.getElementById("detail-content");
  const $copyBtn = document.getElementById("btn-copy-detail");

  $title.textContent = `Detalle · ${usuario}`;
  $content.innerHTML = `<div class="state-loading"><div class="spinner"></div><p>Cargando…</p></div>`;
  $copyBtn.disabled = true;
  $copyBtn.dataset.usuario = "";
  $modal.hidden = false;

  try {
    const p = await api(`/api/admin/participants/${encodeURIComponent(usuario)}`);

    const row = (label, value, opts = {}) => `
      <div class="detail-row">
        <span class="detail-label">${label}</span>
        <span class="detail-value ${opts.mono ? 'mono' : ''}">
          ${opts.html ? opts.html : escapeHtml(value || '—')}
        </span>
      </div>
    `;

    const link = (url) => url
      ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener" class="detail-link">${escapeHtml(url)}</a>`
      : '—';

    const emailBadge = p.email_sent_at
      ? `<span class="badge badge-ok">✓ ${formatDate(p.email_sent_at)}</span>`
      : `<span class="badge badge-warn">Pendiente</span>`;

    const assignBadge = p.has_assignment
      ? `<span class="badge badge-ok">✓ Asignado</span>`
      : `<span class="badge badge-warn">Pendiente</span>`;

    $content.innerHTML = `
      <h4 class="detail-section">Datos personales</h4>
      ${row("Usuario", p.usuario, { mono: true })}
      ${row("Nombre completo", p.nombre)}
      ${row("Email", p.email)}
      ${row("WhatsApp", p.whatsapp)}

      <h4 class="detail-section">Steam</h4>
      ${row("Usuario de Steam", p.steam_usuario, { mono: true })}
      ${row("Perfil", null, { html: link(p.steam_perfil) })}
      ${row("Wishlist", null, { html: link(p.steam_wishlist) })}

      <h4 class="detail-section">Preferencias</h4>
      ${row("Géneros", p.generos)}
      ${row("No quiere recibir", p.no_recibir)}
      ${row("Ampliación de presupuesto", p.ampliacion)}

      <h4 class="detail-section">Estado</h4>
      ${row("Email enviado", null, { html: emailBadge })}
      ${row("Asignación", null, { html: assignBadge })}
    `;

    $copyBtn.disabled = false;
    $copyBtn.dataset.usuario = usuario;
  } catch (err) {
    $content.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

/* ── Copiar credenciales ─────────────────────────── */
async function copyCredentials(usuario) {
  try {
    const c = await api(`/api/admin/credentials/${encodeURIComponent(usuario)}`);
    const texto =
      `🎁 Amigo Secreto\n\n` +
      `Usuario: ${c.usuario}\n` +
      `Código: ${c.codigo}\n` +
      `PIN: ${c.pin}\n\n` +
      `Ingresa en: ${location.origin}/`;

    await navigator.clipboard.writeText(texto);
    toast(`📋 Credenciales de ${usuario} copiadas`, "ok");
  } catch (err) {
    toast(`❌ ${err.message}`, "fail", 5000);
  }
}

/* ── Handlers del modal ──────────────────────────── */
document.getElementById("btn-copy-detail").addEventListener("click", (e) => {
  const usuario = e.currentTarget.dataset.usuario;
  if (usuario) copyCredentials(usuario);
});

document.querySelectorAll("#detail-modal [data-close]").forEach((el) => {
  el.addEventListener("click", () => {
    document.getElementById("detail-modal").hidden = true;
  });
});

/* ── Sorteo ──────────────────────────────────────── */
document.getElementById("btn-run-sorteo").addEventListener("click", async () => {
  if (!confirm("¿Ejecutar el sorteo ahora?\n\nSolo se puede ejecutar una vez.")) return;
  try {
    const r = await api("/api/admin/sorteo/run", { method: "POST" });
    toast(`✅ Sorteo ejecutado · ${r.total} asignados`, "ok");
    refresh();
  } catch (err) {
    toast(`❌ ${err.message}`, "fail");
  }
});

document.getElementById("btn-reset-sorteo").addEventListener("click", async () => {
  if (!confirm("¿Reiniciar TODAS las asignaciones?\n\nDeberás volver a ejecutar el sorteo.")) return;
  try {
    const r = await api("/api/admin/sorteo/reset", { method: "POST" });
    toast(`♻️ ${r.reseteados} asignaciones eliminadas`, "ok");
    refresh();
  } catch (err) {
    toast(`❌ ${err.message}`, "fail");
  }
});

/* ── Carga de participantes ──────────────────────── */
const $csvInput    = document.getElementById("csv-input");
const $btnUpload   = document.getElementById("btn-upload-csv");
const $uploadStat  = document.getElementById("upload-status");
const $btnAddMan   = document.getElementById("btn-add-manual");
const $manualStat  = document.getElementById("manual-status");
const $btnTemplate = document.getElementById("btn-download-template");

$csvInput.addEventListener("change", () => {
  $btnUpload.disabled = !$csvInput.files || $csvInput.files.length === 0;
});

$btnUpload.addEventListener("click", async () => {
  const file = $csvInput.files && $csvInput.files[0];
  if (!file) return;

  $btnUpload.disabled = true;
  $btnUpload.textContent = "⏳ Subiendo…";
  $uploadStat.hidden = true;

  const fd = new FormData();
  fd.append("file", file);

  try {
    const r = await api("/api/admin/participants/upload-csv", {
      method: "POST",
      body: fd,
    });
    const insertados = r.insertados ?? r.inserted ?? 0;
    const omitidos   = r.omitidos ?? r.skipped ?? 0;
    $uploadStat.textContent =
      `✅ ${insertados} participantes insertados` +
      (omitidos ? ` · ${omitidos} omitidos` : "");
    $uploadStat.hidden = false;
    $csvInput.value = "";
    toast(`📤 CSV cargado · ${insertados} insertados`, "ok");
    await refresh();
  } catch (err) {
    $uploadStat.textContent = `❌ ${err.message}`;
    $uploadStat.hidden = false;
    toast(`❌ ${err.message}`, "fail", 6000);
  } finally {
    $btnUpload.disabled = false;
    $btnUpload.textContent = "📤 Subir CSV";
  }
});

$btnAddMan.addEventListener("click", async () => {
  const usuario  = document.getElementById("manual-usuario").value.trim();
  const nombre   = document.getElementById("manual-nombre").value.trim();
  const email    = document.getElementById("manual-email").value.trim();
  const whatsapp = document.getElementById("manual-whatsapp").value.trim();

  $manualStat.hidden = true;
  if (!usuario || !nombre || !email) {
    $manualStat.textContent = "⚠️ Usuario, nombre y email son obligatorios";
    $manualStat.hidden = false;
    return;
  }

  $btnAddMan.disabled = true;
  $btnAddMan.textContent = "⏳";

  try {
    const r = await api("/api/admin/participants/upload", {
      method: "POST",
      body: JSON.stringify({
        participantes: [{ usuario, nombre, email, whatsapp }],
      }),
    });
    const insertados = r.insertados ?? r.inserted ?? 0;
    if (insertados > 0) {
      $manualStat.textContent = `✅ ${usuario} agregado`;
      document.getElementById("manual-usuario").value = "";
      document.getElementById("manual-nombre").value = "";
      document.getElementById("manual-email").value = "";
      document.getElementById("manual-whatsapp").value = "";
      toast(`✅ ${usuario} agregado`, "ok");
      await refresh();
    } else {
      $manualStat.textContent = "⚠️ No se insertó (¿usuario duplicado?)";
    }
    $manualStat.hidden = false;
  } catch (err) {
    $manualStat.textContent = `❌ ${err.message}`;
    $manualStat.hidden = false;
    toast(`❌ ${err.message}`, "fail", 6000);
  } finally {
    $btnAddMan.disabled = false;
    $btnAddMan.textContent = "➕ Agregar";
  }
});

$btnTemplate.addEventListener("click", () => {
  const csv = CSV_HEADERS.join(",") + "\n" +
    "juanperez,Juan Pérez,juan@example.com,+51999111222," +
    "juan_steam,https://steamcommunity.com/id/juanperez," +
    "https://store.steampowered.com/wishlist/id/juanperez/," +
    "RPG,Acción,Libros,100\n";
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "participantes_plantilla.csv";
  a.click();
  URL.revokeObjectURL(a.href);
});

/* ── Procesamiento y carga de datos (scripts .py) ── */
const $dataOutput  = document.getElementById("data-run-output");
const $dataConsole = document.getElementById("data-run-console");

function showDataOutput(result) {
  $dataOutput.hidden = false;
  const header = result.ok
    ? "✅ Script ejecutado correctamente\n\n"
    : `❌ Script falló (returncode=${result.returncode})\n\n`;
  const parts = [header];
  if (result.stdout) parts.push("── STDOUT ──\n" + result.stdout);
  if (result.stderr) parts.push("── STDERR ──\n" + result.stderr);
  $dataConsole.textContent = parts.join("\n");
  $dataConsole.scrollTop = 0;
}

async function runDataScript(kind, btn) {
  const cfgMap = {
    process:  { url: "/api/admin/data/process", body: null,
                loading: "⏳ Procesando…", original: "🧮 Procesar datos (Excel → CSV)" },
    load:     { url: "/api/admin/data/load", body: { recreate: false },
                loading: "⏳ Cargando…", original: "⬆️ Cargar CSV → PostgreSQL" },
    recreate: { url: "/api/admin/data/load", body: { recreate: true },
                loading: "⏳ Recreando…", original: "♻️ Recrear y cargar" },
  };
  const cfg = cfgMap[kind];
  if (!cfg) return;

  if (kind === "recreate" &&
      !confirm("¿Borrar y recrear TODAS las tablas antes de cargar?\n\nSe perderán los datos actuales.")) {
    return;
  }

  btn.disabled = true;
  btn.textContent = cfg.loading;
  $dataOutput.hidden = true;

  try {
    const opts = { method: "POST" };
    if (cfg.body !== null) {
      opts.body = JSON.stringify(cfg.body);
    }
    const r = await api(cfg.url, opts);
    showDataOutput(r);
    if (r.ok) {
      toast(`✅ ${kind === "process" ? "Procesamiento" : "Carga"} completado`, "ok", 5000);
      await refresh();
    } else {
      toast(`❌ Falló (ver salida)`, "fail", 6000);
    }
  } catch (err) {
    $dataOutput.hidden = false;
    $dataConsole.textContent = `❌ ${err.message}`;
    toast(`❌ ${err.message}`, "fail", 6000);
  } finally {
    btn.disabled = false;
    btn.textContent = cfg.original;
  }
}

document.getElementById("btn-run-process")
  .addEventListener("click", (e) => runDataScript("process", e.currentTarget));
document.getElementById("btn-run-load")
  .addEventListener("click", (e) => runDataScript("load", e.currentTarget));
document.getElementById("btn-run-load-recreate")
  .addEventListener("click", (e) => runDataScript("recreate", e.currentTarget));

/* ── Init ────────────────────────────────────────── */
if (sessionStorage.getItem(TOKEN_KEY)) {
  showPanel();
}