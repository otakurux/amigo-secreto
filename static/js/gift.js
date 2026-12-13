const token  = localStorage.getItem("as_token");
const nombre = localStorage.getItem("as_nombre");

if (!token) window.location.replace("/");

document.getElementById("user-greeting").textContent = nombre ? `Hola, ${nombre}` : "";

document.getElementById("btn-logout").addEventListener("click", () => {
  localStorage.removeItem("as_token");
  localStorage.removeItem("as_nombre");
  localStorage.removeItem("as_usuario");
  window.location.href = "/";
});

const $loading = document.getElementById("loading");
const $error   = document.getElementById("error-state");
const $card    = document.getElementById("gift-card");

function showError(title, msg) {
  $loading.hidden = true;
  $card.hidden = true;
  document.getElementById("error-title").textContent = title;
  document.getElementById("error-msg").textContent = msg;
  $error.hidden = false;
}

function renderTags(container, rawText, emptyText) {
  container.innerHTML = "";
  const items = (rawText || "").split(/[,;|]/).map((s) => s.trim()).filter(Boolean);
  if (items.length === 0) {
    if (emptyText) {
      const el = document.createElement("span");
      el.className = "tag";
      el.textContent = emptyText;
      container.appendChild(el);
    }
    return;
  }
  items.slice(0, 12).forEach((txt) => {
    const el = document.createElement("span");
    el.className = "tag";
    el.textContent = txt;
    container.appendChild(el);
  });
}

async function loadAssignment() {
  try {
    const res = await fetch("/api/me/assignment", {
      headers: { "Authorization": `Bearer ${token}` },
    });

    if (res.status === 401) {
      localStorage.removeItem("as_token");
      return window.location.replace("/");
    }

    if (res.status === 409) {
      return showError(
        "El sorteo aún no se ha ejecutado",
        "Espera a que el organizador realice el sorteo. Vuelve a intentarlo más tarde."
      );
    }

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "No se pudo obtener tu amigo secreto.");
    }

    const { amigo_secreto } = await res.json();

    document.getElementById("friend-name").textContent = amigo_secreto.nombre;
    renderTags(document.getElementById("friend-genres"), amigo_secreto.generos, "Sin preferencias declaradas");
    renderTags(document.getElementById("friend-avoid"), amigo_secreto.no_recibir, "Sin restricciones declaradas");

    const $steam = document.getElementById("link-steam");
    const $wish  = document.getElementById("link-wishlist");

    if (amigo_secreto.steam_perfil) {
      $steam.href = amigo_secreto.steam_perfil;
    } else {
      $steam.style.display = "none";
    }

    if (amigo_secreto.steam_wishlist) {
      $wish.href = amigo_secreto.steam_wishlist;
    } else {
      $wish.style.display = "none";
    }

    $loading.hidden = true;
    $card.hidden = false;
  } catch (err) {
    showError("Error", err.message || "Error de conexión.");
  }
}

loadAssignment();