"use strict";
// Idioma de la web: español o inglés. Se elige en la cabecera y se recuerda; si no, el del navegador.
// Los textos del HTML están en español y llevan su traducción en data-en / data-en-title /
// data-en-placeholder / data-en-aria-label; en el JS, t("español", "English").

const LANG = (() => {
  try { const l = localStorage.getItem("skkst-lang"); if (l === "es" || l === "en") return l; } catch { /* sin almacenamiento */ }
  return (navigator.language || "").toLowerCase().startsWith("es") ? "es" : "en";
})();
const EN = LANG === "en";
const LOCALE = EN ? "en-GB" : "es-ES";
const t = (es, en) => (EN ? en : es);
// Número con n decimales y el separador del idioma ("1,26" / "1.26").
const dec = (v, n) => { const s = Number(v).toFixed(n); return EN ? s : s.replace(".", ","); };
// "1 pasada" / "3 pasadas" — "1 effort" / "3 efforts".
const plural = (n, es1, esN, en1, enN) => `${n} ${n === 1 ? t(es1, en1) : t(esN, enN)}`;

function applyLang() {
  document.documentElement.lang = LANG;
  const sel = document.getElementById("langSel");
  if (sel) {
    sel.value = LANG;
    sel.addEventListener("change", () => {
      try { localStorage.setItem("skkst-lang", sel.value); } catch { /* sin almacenamiento */ }
      location.reload();
    });
  }
  if (!EN) return;
  for (const el of document.querySelectorAll("[data-en]")) el.innerHTML = el.dataset.en;
  for (const el of document.querySelectorAll("[data-en-title]")) el.title = el.dataset.enTitle;
  for (const el of document.querySelectorAll("[data-en-placeholder]")) el.placeholder = el.dataset.enPlaceholder;
  for (const el of document.querySelectorAll("[data-en-aria-label]")) el.setAttribute("aria-label", el.dataset.enAriaLabel);
}
applyLang();
