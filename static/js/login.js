const form      = document.getElementById("login-form");
const errorBox  = document.getElementById("error");
const submitBtn = document.getElementById("btn-login");

function showError(msg) { errorBox.textContent = msg; errorBox.hidden = false; }
function clearError()   { errorBox.hidden = true; errorBox.textContent = ""; }
function setLoading(on) {
  submitBtn.disabled = on;
  submitBtn.textContent = on ? "Verificando…" : "Consultar mi amigo secreto";
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();

  const usuario = document.getElementById("usuario").value.trim();
  const codigo  = document.getElementById("codigo").value.trim().toUpperCase();
  const pin     = document.getElementById("pin").value.trim();

  if (!usuario || !codigo || !pin) return showError("Completa todos los campos.");
  if (!/^\d{4}$/.test(pin)) return showError("El PIN debe tener 4 dígitos.");

  setLoading(true);
  try {
    const res = await fetch("/api/auth/participant/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario, codigo, pin }),
    });

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "Credenciales incorrectas.");
    }

    const data = await res.json();
    localStorage.setItem("as_token",   data.token);
    localStorage.setItem("as_nombre",  data.nombre);
    localStorage.setItem("as_usuario", data.usuario);
    window.location.href = "/gift";
  } catch (err) {
    showError(err.message || "Error de conexión.");
  } finally {
    setLoading(false);
  }
});