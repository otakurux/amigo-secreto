/**
 * Landing page: búsqueda expandible, scroll reveal, parallax suave,
 * navegación smooth, CTA del hero vinculado al formulario.
 */

/* ── Scroll reveal con IntersectionObserver ─────────────── */
const revealObs = new IntersectionObserver(
  (entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        e.target.classList.add("revealed");
        revealObs.unobserve(e.target);
      }
    });
  },
  { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
);
document.querySelectorAll(".reveal").forEach((el) => revealObs.observe(el));

/* ── Parallax suave ─────────────────────────────────────── */
const parallaxEls = document.querySelectorAll("[data-parallax]");
let raf = null;
window.addEventListener("scroll", () => {
  if (raf) return;
  raf = requestAnimationFrame(() => {
    const y = window.scrollY;
    parallaxEls.forEach((el) => {
      const speed = parseFloat(el.dataset.parallax) || 0.2;
      el.style.transform = `translate3d(0, ${y * speed}px, 0)`;
    });
    raf = null;
  });
}, { passive: true });

/* ── Búsqueda expandible ────────────────────────────────── */
const searchBox = document.getElementById("search-box");
const searchInput = document.getElementById("site-search");
if (searchBox && searchInput) {
  searchInput.addEventListener("focus", () => searchBox.classList.add("expanded"));
  searchInput.addEventListener("blur",  () => searchBox.classList.remove("expanded"));
}

/* ── Botón GULIR ────────────────────────────────────────── */
document.getElementById("scroll-gulir")?.addEventListener("click", () => {
  document.getElementById("gallery")?.scrollIntoView({ behavior: "smooth" });
});

/* ── Botón flotante (+) ─────────────────────────────────── */
document.getElementById("fab-contact")?.addEventListener("click", () => {
  document.getElementById("login-anchor")?.scrollIntoView({ behavior: "smooth" });
});

/* ── CTA hero → scroll al formulario ────────────────────── */
document.getElementById("cta-login")?.addEventListener("click", () => {
  document.getElementById("login-anchor")?.scrollIntoView({ behavior: "smooth" });
  setTimeout(() => document.getElementById("usuario")?.focus(), 400);
});

/* ── Navegación con iconos → scroll smooth ──────────────── */
document.querySelectorAll('a[href^="#"]').forEach((a) => {
  a.addEventListener("click", (e) => {
    const id = a.getAttribute("href").slice(1);
    if (!id) return;
    const target = document.getElementById(id);
    if (target) {
      e.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
});