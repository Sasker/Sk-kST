"use strict";
// Utilidades compartidas por todas las pestañas.

const $ = (id) => document.getElementById(id);
const R = 6371008.8, DEG = Math.PI / 180;

function haversine(a, b) {
  const p1 = a[0] * DEG, p2 = b[0] * DEG, dp = p2 - p1, dl = (b[1] - a[1]) * DEG;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
function fmtTime(s) {
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}
function fmtDelta(s) {
  if (s == null) return "";
  const r = Math.round(s);
  return r === 0 ? "0:00" : (r > 0 ? "+" : "-") + fmtTime(Math.abs(r));
}
const fmtKm = (m) => dec(m / 1000, 2) + " km";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (iso) => new Date(iso).toLocaleDateString(LOCALE, { day: "2-digit", month: "2-digit", year: "numeric" });
const fmtDateTime = (iso) => new Date(iso).toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
// Tipos de actividad (los mismos códigos que sports.py).
const SPORTS = {
  bike: t("Bici", "Ride"), indoor: t("Rodillo", "Indoor ride"), hike: t("Caminata / senderismo", "Walk / hike"),
  run: t("Correr", "Run"), swim: t("Natación", "Swim"), strength: t("Pesas", "Weights"),
  workout: t("Entrenamiento", "Workout"), other: t("Otro", "Other"),
};
// Dificultad de la ruta (km equivalentes en llano) en palabras.
const DIFFICULTY = [[30, t("fácil", "easy")], [50, t("moderada", "moderate")], [75, t("exigente", "demanding")], [110, t("dura", "hard")], [Infinity, t("muy dura", "very hard")]];
const difficultyName = (d) => DIFFICULTY.find(([max]) => d < max)[1];
const DIFFICULTY_HELP = t("Kilómetros equivalentes en llano: la distancia más lo que cuesta subir (100 m, como 3,5 km; más en rampas de más del 8 %). No tiene en cuenta lo técnico del terreno.",
  "Equivalent flat kilometres: the distance plus the cost of climbing (100 m, like 3.5 km; more on ramps over 8%). It does not consider how technical the terrain is.");
// Desplegable para cambiar el tipo de una actividad; la primera opción vuelve al detectado.
function sportSelectHTML(a) {
  const auto = SPORTS[a.sport_auto] || SPORTS.bike;
  return `<select class="sportSel" data-sport="${a.id}" title="${t("Tipo de actividad", "Activity type")}">
    <option value="">${t("Automático", "Automatic")}: ${auto}</option>` +
    Object.entries(SPORTS).map(([k, v]) => `<option value="${k}" ${a.sport_manual && a.sport === k ? "selected" : ""}>${v}</option>`).join("") + "</select>";
}
async function saveSport(sel) {
  const a = await api("POST", `/api/activities/${sel.dataset.sport}/sport`, { sport: sel.value || null });
  toast(t("Tipo guardado", "Type saved"));
  App.loadSegments(); // las pasadas por los segmentos pueden haber cambiado
  return a;
}
// Filtro por tipo de Actividades y Resumen: solo los tipos que hay, y se recuerda.
function fillSportFilter(sel, acts, key) {
  const have = Object.keys(SPORTS).filter((k) => acts.some((a) => a.sport === k));
  let v = sel.value || (() => { try { return localStorage.getItem(key); } catch { return ""; } })() || "";
  if (!have.includes(v)) v = "";
  sel.innerHTML = `<option value="">${t("Todos los tipos", "All types")}</option>` + have.map((k) => `<option value="${k}">${SPORTS[k]}</option>`).join("");
  sel.value = v;
  sel.hidden = have.length < 2;
}
const rememberFilter = (sel, key) => { try { localStorage.setItem(key, sel.value); } catch { /* sin almacenamiento */ } };

const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// Tramos de pendiente (los mismos que los campos Perfil y Desnivel del Karoo: RideColors.grade).
const GRADE_BANDS = [[19, "#7404A8"], [16, "#8E0B1E"], [13, "#D7040A"], [10, "#ED6707"], [7, "#FCA40E"],
  [4, "#F5E313"], [2, "#B2D40F"], [-2, "#5CC066"], [-6, "#3298C4"], [-10, "#1A74B3"], [-Infinity, "#104F89"]];
const gradeColor = (g) => GRADE_BANDS.find(([min]) => g >= min)[1];

// Una parada de 20 s o más dentro de un segmento: el tiempo es el que es, pero no sirve para comparar.
const stopTag = (s) => (s ? `<span class="stopTag" title="${t("Parado", "Stopped")} ${fmtTime(s)}">⏸ ${fmtTime(s)}</span>` : "");
const stopText = (time, stop) => (stop ? t(`⏸ ${fmtTime(stop)} parado · ${fmtTime(time - stop)} en marcha`, `⏸ ${fmtTime(stop)} stopped · ${fmtTime(time - stop)} moving`) : "");

let toastTimer;
function toast(msg, error = false) {
  const box = $("toast");
  box.textContent = msg; box.className = error ? "error" : ""; box.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (box.hidden = true), error ? 6000 : 3000);
}

async function api(method, url, body) {
  const opts = { method, headers: { "X-Lang": LANG } }; // el servidor responde en el mismo idioma
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Error ${r.status}`);
  return data;
}

// Sigue un trabajo en segundo plano (importar, buscar pasadas) hasta que termina.
// onTick(estado) se llama cada medio segundo; devuelve el estado final o lanza el error.
async function pollJob(job, onTick) {
  for (;;) {
    const st = await api("GET", `/api/jobs/${job}`);
    if (st.state === "error") throw new Error(st.error || t("La tarea falló", "The task failed"));
    if (onTick) onTick(st);
    if (st.state === "done") return st;
    await new Promise((r) => setTimeout(r, 500));
  }
}

// ---------- mapas ---------------------------------------------------------------------------
function makeMap(id) {
  const map = L.map(id, { zoomControl: true }).setView([40.4, -3.7], 6);
  const base = {
    "OpenStreetMap": L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      { maxZoom: 19, attribution: "&copy; OpenStreetMap" }),
    "OpenTopoMap": L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
      { maxZoom: 17, attribution: "&copy; OpenStreetMap, SRTM | &copy; OpenTopoMap (CC-BY-SA)" }),
    "CyclOSM": L.tileLayer("https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png",
      { maxZoom: 20, attribution: "&copy; OpenStreetMap | CyclOSM" }),
  };
  base["OpenStreetMap"].addTo(map);
  map._layersControl = L.control.layers(base).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  return map;
}
const pinIcon = (cls) => L.divIcon({ className: "", html: `<div class="pin ${cls}"></div>`, iconSize: [16, 16], iconAnchor: [8, 8] });
const bboxBounds = (b) => [[b[0], b[1]], [b[2], b[3]]];

// Polilínea coloreada por pendiente a partir del perfil del segmento (cada step_m metros).
function drawGradeLine(layer, poly, profile, weight = 6) {
  const cum = [0];
  for (let i = 1; i < poly.length; i++) cum.push(cum[i - 1] + haversine(poly[i - 1], poly[i]));
  const at = (s) => {
    let i = 1; while (i < poly.length - 1 && cum[i] < s) i++;
    const f = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1);
    return [poly[i - 1][0] + f * (poly[i][0] - poly[i - 1][0]), poly[i - 1][1] + f * (poly[i][1] - poly[i - 1][1])];
  };
  const { step_m, elev } = profile, L0 = cum[cum.length - 1];
  L.polyline(poly, { color: "#000", weight: weight + 3, opacity: 0.35, interactive: false }).addTo(layer);
  for (let k = 0; k < elev.length - 1; k++) {
    const s0 = k * step_m, s1 = Math.min((k + 1) * step_m, L0);
    const pts = [at(s0)];
    for (let i = 1; i < poly.length - 1; i++) if (cum[i] > s0 && cum[i] < s1) pts.push(poly[i]);
    pts.push(at(s1));
    L.polyline(pts, { color: gradeColor(smoothGrade(elev, k, step_m)), weight, opacity: 1, interactive: false }).addTo(layer);
  }
  return cum;
}
function smoothGrade(elev, k, step_m) {
  const a = Math.max(0, k - 1), b = Math.min(elev.length - 1, k + 2); // suavizado ±1 paso
  return ((elev[b] - elev[a]) / ((b - a) * step_m)) * 100;
}

// Leyenda de las bandas de pendiente (las mismas del Karoo).
function gradeLegendHTML() {
  const labels = GRADE_BANDS.map(([min], i) => {
    const n = (v) => String(v).replace("-", "−");
    return i === 0 ? "≥" + min : min === -Infinity ? "<" + n(GRADE_BANDS[i - 1][0]) : n(min);
  });
  return `<span class="glabel">${t("Pendiente %", "Grade %")}</span>` + GRADE_BANDS.map(([, c], i) =>
    `<span class="gchip" style="background:${c}"></span><span class="glabel">${labels[i]}</span>`).reverse().join(""); // de bajada a subida
}

// Perfil remuestreado cada step metros (con un suavizado ligero) a partir de [[dist, ele], ...]:
// sirve para colorear por pendiente una ruta completa sin que el ruido de la altitud pinte rayas.
function resampleProfile(pts, step = 25) {
  const valid = pts.filter((p) => p[1] != null);
  if (valid.length < 2) return null;
  const L0 = pts[pts.length - 1][0], n = Math.max(1, Math.ceil(L0 / step));
  const raw = [];
  let j = 0;
  for (let k = 0; k <= n; k++) {
    const m = Math.min(k * step, L0);
    while (j < valid.length - 2 && valid[j + 1][0] < m) j++;
    const a = valid[j], b = valid[j + 1], f = Math.max(0, Math.min(1, (m - a[0]) / ((b[0] - a[0]) || 1)));
    raw.push(a[1] + f * (b[1] - a[1]));
  }
  const elev = raw.map((_, k) => {
    const lo = Math.max(0, k - 2), hi = Math.min(raw.length - 1, k + 2);
    let sum = 0; for (let i = lo; i <= hi; i++) sum += raw[i];
    return sum / (hi - lo + 1);
  });
  return { step_m: step, elev, pts: elev.map((e, k) => [Math.min(k * step, L0), e]) };
}

// ---------- perfil de elevación (solo lectura) ------------------------------------------------
// pts: [[dist_m, ele|null], ...]. bands: [{a, b, color}] tramos rellenos de color.
// grade: {step_m, elev} → colorea todo el perfil por pendiente.
// bars: [{a, b, color}] tramos marcados con una barra fina bajo el perfil (no tapan los colores).
function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1)), n = raw / p;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * p;
}
class ElevationChart {
  constructor(canvas, tip, onHover) {
    this.cv = canvas; this.ctx = canvas.getContext("2d"); this.tip = tip; this.onHover = onHover;
    this.pts = null; this.bands = []; this.grade = null; this.bars = []; this.hover = null; this.markers = [];
    this.hr = null; // {pts: [[m, ppm], ...], line: dibujarlo encima, limits, colors}: pulso y sus zonas
    this.gap = null; // {pts: [[m, s], ...], text}: ventaja acumulada en una comparación
    this.focus = null; // {a, b}: tramo ampliado
    canvas.addEventListener("dblclick", () => this.focus && this.zoom(null));
    canvas.addEventListener("mousemove", (e) => this.scale && this.setHover(this.mAt(e.offsetX), true));
    canvas.addEventListener("mouseleave", () => this.setHover(null, true));
    window.addEventListener("resize", () => this.draw());
  }
  set(pts, { bands = [], grade = null, bars = [] } = {}) {
    this.pts = pts; this.bands = bands; this.grade = grade; this.bars = bars; this.hover = null;
    this.hr = null; this.gap = null; this.focus = null; this.draw();
  }
  // Pendiente (%) en m, medida sobre ±50 m (como el campo del Karoo, sin el ruido punto a punto).
  gradeAt(m) {
    const L0 = this.pts[this.pts.length - 1][0], a = Math.max(0, m - 50), b = Math.min(L0, m + 50);
    const ea = this.eleAt(a), eb = this.eleAt(b);
    return b - a > 1 && ea != null && eb != null ? ((eb - ea) / (b - a)) * 100 : null;
  }
  mAt(px) { const s = this.scale; return Math.max(s.v0, Math.min(s.v1, s.v0 + ((px - 44) / (s.W - 56)) * (s.v1 - s.v0))); }
  // Amplía un tramo {a, b} con un poco de lo que hay antes y después; null: toda la ruta.
  zoom(range) {
    this.focus = range; this.hover = null; if (this.tip) this.tip.hidden = true;
    this.draw();
    if (this.onZoom) this.onZoom(range);
  }
  eleAt(m) {
    const P = this.pts; let lo = 0, hi = P.length - 1;
    if (m <= P[0][0]) return P[0][1];
    if (m >= P[hi][0]) return P[hi][1];
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (P[mid][0] <= m) lo = mid; else hi = mid; }
    const a = P[lo], b = P[hi]; if (a[1] == null || b[1] == null) return a[1] ?? b[1];
    return a[1] + ((m - a[0]) / ((b[0] - a[0]) || 1)) * (b[1] - a[1]);
  }
  setHover(m, fromChart = false) {
    this.hover = m; this.draw();
    if (this.tip) {
      if (m == null || !this.scale) this.tip.hidden = true;
      else {
        const e = this.eleAt(m), g = this.gradeAt(m);
        this.tip.hidden = false;
        this.tip.textContent = `${fmtKm(m)}${e != null ? " · " + Math.round(e) + " m" : ""}` +
          `${g != null ? " · " + dec(g, 1) + " %" : ""}` + (this.hr ? this.hrText(m) : "") + (this.gap ? this.gap.text(m) : "");
        // A la derecha del cursor o, si no cabe entera, a la izquierda (se mide: con el pulso es más larga).
        this.tip.style.left = "0";
        const px = this.scale.x(m), w = this.tip.offsetWidth;
        this.tip.style.left = `${px + 8 + w <= this.scale.W ? px + 8 : Math.max(0, px - 8 - w)}px`;
      }
    }
    if (fromChart && this.onHover) this.onHover(m);
  }
  // Ventaja a lo largo de la ruta: por encima de la línea de cero, vas por delante.
  drawGap(ctx, x, top, bottom, right, v0, v1) {
    const P = this.gap.pts.filter((p) => p[0] >= v0 && p[0] <= v1);
    if (P.length < 2) return;
    const v = P.map((p) => p[1]), hi = Math.max(5, ...v), lo = Math.min(-5, ...v);
    const y = (s) => bottom - ((s - lo) / (hi - lo)) * (bottom - top);
    const path = () => {
      ctx.beginPath();
      P.forEach((p, i) => (i && p[0] - P[i - 1][0] < 200 ? ctx.lineTo(x(p[0]), y(p[1])) : ctx.moveTo(x(p[0]), y(p[1]))));
      ctx.stroke();
    };
    ctx.strokeStyle = cssVar("--text"); ctx.lineWidth = 1; ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(x(v0), y(0)); ctx.lineTo(x(v1), y(0)); ctx.stroke(); ctx.setLineDash([]);
    ctx.lineJoin = "round";
    ctx.strokeStyle = cssVar("--panel"); ctx.lineWidth = 5; path();
    ctx.strokeStyle = cssVar("--text"); ctx.lineWidth = 2.2; path();
    ctx.fillStyle = cssVar("--text"); ctx.textAlign = "right";
    if (Math.max(...v) > 5) ctx.fillText(fmtDelta(hi), right, y(hi) + 10);
    if (Math.min(...v) < -5) ctx.fillText(fmtDelta(lo), right, y(lo) - 3);
    ctx.textAlign = "left";
  }
  zoneOf(bpm) { return this.hr.limits.filter((x) => bpm >= x).length; }
  hrText(m) {
    const p = this.hr.pts.reduce((b, q) => (Math.abs(q[0] - m) < Math.abs(b[0] - m) ? q : b));
    if (Math.abs(p[0] - m) > 150) return "";
    const z = this.hr.limits ? this.zoneOf(p[1]) : 0;
    return ` · ${p[1]} ${t("ppm", "bpm")}${z ? ` (Z${z})` : ""}`;
  }
  // Banda con el color de la zona de pulso de cada tramo, bajo la de los segmentos.
  drawZones(ctx, x, y, v0, v1) {
    const P = this.hr.pts;
    P.forEach((p, i) => {
      const a = i && p[0] - P[i - 1][0] < 150 ? (P[i - 1][0] + p[0]) / 2 : p[0] - 25;
      const b = i < P.length - 1 && P[i + 1][0] - p[0] < 150 ? (p[0] + P[i + 1][0]) / 2 : p[0] + 25;
      if (b < v0 || a > v1) return;
      const xa = x(Math.max(a, v0));
      ctx.fillStyle = this.hr.colors[this.zoneOf(p[1])];
      ctx.fillRect(xa, y, x(Math.min(b, v1)) - xa + 0.6, 6); // +0,6: sin rayas entre tramos
    });
  }
  drawHr(ctx, x, top, bottom, right, v0, v1) {
    const P = this.hr.pts.filter((p) => p[0] >= v0 && p[0] <= v1);
    if (P.length < 2) return;
    const v = P.map((p) => p[1]), lo = Math.floor(Math.min(...v) / 10) * 10, hi = Math.max(lo + 20, Math.ceil(Math.max(...v) / 10) * 10);
    const y = (b) => bottom - ((b - lo) / (hi - lo)) * (bottom - top);
    const path = () => {
      ctx.beginPath();
      P.forEach((p, i) => (i && p[0] - P[i - 1][0] < 400 ? ctx.lineTo(x(p[0]), y(p[1])) : ctx.moveTo(x(p[0]), y(p[1]))));
      ctx.stroke();
    };
    ctx.lineJoin = "round";
    ctx.strokeStyle = cssVar("--panel"); ctx.lineWidth = 4; path(); // borde: se ve sobre cualquier pendiente
    ctx.strokeStyle = "#c2185b"; ctx.lineWidth = 1.8; path();
    ctx.fillStyle = "#c2185b"; ctx.textAlign = "right";
    for (const b of [lo, hi]) ctx.fillText(`${b} ${t("ppm", "bpm")}`, right, y(b) + (b === lo ? -3 : 10));
    ctx.textAlign = "left";
  }
  draw() {
    const cv = this.cv, ctx = this.ctx, dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    if (!W || !H) return;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (!this.pts || this.pts.length < 2) { this.scale = null; return; }
    const P = this.pts, L0 = P[P.length - 1][0] || 1, zones = !!(this.hr && this.hr.limits),
      PAD = { l: 44, r: 12, t: 12, b: 22 + (this.bars.length ? 10 : 0) + (zones ? 9 : 0) };
    // Tramo a la vista: toda la ruta o el ampliado, con un 8 % de margen a cada lado.
    const pad = this.focus ? Math.max(100, (this.focus.b - this.focus.a) * 0.08) : 0;
    const v0 = this.focus ? Math.max(0, this.focus.a - pad) : 0, v1 = this.focus ? Math.min(L0, this.focus.b + pad) : L0;
    const eles = P.filter((p) => p[0] >= v0 && p[0] <= v1).map((p) => p[1]).filter((e) => e != null);
    let lo = eles.length ? Math.min(...eles) : 0, hi = eles.length ? Math.max(...eles) : 1;
    const span = Math.max(hi - lo, 20); lo -= span * 0.08; hi = lo + span * 1.2;
    const x = (m) => PAD.l + ((m - v0) / (v1 - v0)) * (W - PAD.l - PAD.r);
    const y = (e) => H - PAD.b - (((e ?? lo) - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
    this.scale = { x, L0, W, v0, v1 };
    const muted = cssVar("--muted"), border = cssVar("--border");
    ctx.font = "11px system-ui"; ctx.fillStyle = muted; ctx.strokeStyle = border; ctx.lineWidth = 1;
    const stepE = niceStep((hi - lo) / 4);
    for (let e = Math.ceil(lo / stepE) * stepE; e <= hi; e += stepE) {
      ctx.beginPath(); ctx.moveTo(PAD.l, y(e)); ctx.lineTo(W - PAD.r, y(e)); ctx.stroke();
      ctx.fillText(`${Math.round(e)} m`, 4, y(e) + 4);
    }
    const stepD = niceStep((v1 - v0) / Math.max(2, Math.floor((W - 56) / 60)));
    for (let d = Math.ceil(v0 / stepD) * stepD; d <= v1; d += stepD) ctx.fillText(`${(d / 1000).toFixed(stepD < 100 ? 2 : stepD < 1000 ? 1 : 0)} km`, x(d) - 10, H - 4);
    ctx.save(); ctx.beginPath(); ctx.rect(PAD.l, 0, W - PAD.l - PAD.r, H); ctx.clip(); // al ampliar, nada se sale

    const area = (a, b, fill, stroke) => {
      ctx.beginPath(); ctx.moveTo(x(a), y(lo)); ctx.lineTo(x(a), y(this.eleAt(a)));
      const step = Math.max(1, Math.floor((P.length * (v1 - v0)) / L0 / (W * 2)));
      for (let i = 0; i < P.length; i += step) if (P[i][0] > a && P[i][0] < b) ctx.lineTo(x(P[i][0]), y(P[i][1]));
      ctx.lineTo(x(b), y(this.eleAt(b))); ctx.lineTo(x(b), y(lo)); ctx.closePath();
      ctx.fillStyle = fill; ctx.fill(); if (stroke) { ctx.strokeStyle = stroke; ctx.stroke(); }
    };
    if (this.grade) {
      const { step_m, elev } = this.grade;
      for (let k = 0; k < elev.length - 1; k++) {
        const a = k * step_m, b = Math.min((k + 1) * step_m, L0);
        if (b < v0 || a > v1) continue;
        const c = gradeColor(smoothGrade(elev, k, step_m));
        ctx.lineWidth = 1; area(a, b, c, c);
      }
    } else {
      area(0, L0, "rgba(120,130,150,.25)", "rgba(120,130,150,.9)");
      for (const bd of this.bands) area(bd.a, bd.b, bd.color, bd.color);
    }
    if (this.focus) { // lo que queda fuera del tramo elegido, atenuado
      ctx.fillStyle = `color-mix(in srgb, ${cssVar("--panel")} 55%, transparent)`;
      ctx.fillRect(PAD.l, PAD.t, x(this.focus.a) - PAD.l, H - PAD.b - PAD.t);
      ctx.fillRect(x(this.focus.b), PAD.t, W - PAD.r - x(this.focus.b), H - PAD.b - PAD.t);
    }
    if (this.hr && this.hr.line) this.drawHr(ctx, x, PAD.t + 18, H - PAD.b, W - PAD.r - 2, v0, v1);
    if (this.gap) this.drawGap(ctx, x, PAD.t + 18, H - PAD.b - 2, W - PAD.r - 2, v0, v1);
    if (zones) this.drawZones(ctx, x, H - PAD.b + (this.bars.length ? 11 : 2), v0, v1);
    // Segmentos: una barra fina bajo el eje, para no tapar los colores de la pendiente.
    for (const bar of this.bars) {
      ctx.fillStyle = bar.color;
      ctx.fillRect(x(bar.a), H - PAD.b + 2, Math.max(2, x(bar.b) - x(bar.a)), 6);
    }
    ctx.restore();
    for (const mk of this.markers) {
      ctx.strokeStyle = mk.color; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x(mk.m), PAD.t); ctx.lineTo(x(mk.m), H - PAD.b); ctx.stroke();
      if (mk.label) {
        ctx.font = "bold 11px system-ui"; const w = ctx.measureText(mk.label).width + 8;
        const ty = H - PAD.b - 17; // abajo: arriba lo tapa la leyenda de pendientes
        ctx.fillStyle = mk.color; ctx.fillRect(x(mk.m) - w / 2, ty, w, 15);
        ctx.fillStyle = "#fff"; ctx.fillText(mk.label, x(mk.m) - w / 2 + 4, ty + 11); ctx.font = "11px system-ui";
      }
    }
    if (this.hover != null && this.hover >= v0 && this.hover <= v1) {
      ctx.strokeStyle = muted; ctx.lineWidth = 1; ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(x(this.hover), PAD.t); ctx.lineTo(x(this.hover), H - PAD.b); ctx.stroke(); ctx.setLineDash([]);
    }
  }
}

// Punto (lat, lon) a una distancia m de una lista [[lat, lon, ele, dist], ...].
function pointAtDist(P, m) {
  if (m <= 0) return P[0].slice(0, 2); // solo lat y lon: Leaflet no acepta los 4 valores
  if (m >= P[P.length - 1][3]) return P[P.length - 1].slice(0, 2);
  let lo = 0, hi = P.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (P[mid][3] <= m) lo = mid; else hi = mid; }
  const a = P[lo], b = P[hi], f = (m - a[3]) / ((b[3] - a[3]) || 1);
  return [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])];
}
// Distancia a lo largo de la ruta del punto más cercano a latlng.
function nearestDist(P, latlng) {
  const kx = Math.cos(latlng.lat * DEG) * R * DEG, ky = R * DEG;
  let best = { d: Infinity, m: 0 };
  for (let i = 0; i < P.length - 1; i++) {
    const ax = (P[i][1] - latlng.lng) * kx, ay = (P[i][0] - latlng.lat) * ky;
    const bx = (P[i + 1][1] - latlng.lng) * kx, by = (P[i + 1][0] - latlng.lat) * ky;
    const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
    const f = Math.max(0, Math.min(1, len2 ? -(ax * dx + ay * dy) / len2 : 0));
    const d = Math.hypot(ax + f * dx, ay + f * dy);
    if (d < best.d) best = { d, m: P[i][3] + f * (P[i + 1][3] - P[i][3]) };
  }
  return best;
}

// ---------- datos compartidos y pestañas -------------------------------------------------------
const App = {
  segments: [],
  listeners: [],
  onSegments(fn) { this.listeners.push(fn); },
  async loadSegments() {
    this.segments = await api("GET", "/api/segments");
    $("segCountTab").textContent = this.segments.length || "";
    for (const fn of this.listeners) fn(this.segments);
    return this.segments;
  },
  tabs: {}, // nombre → {show(arg)}
  current: null,
};

function route() {
  let [name, arg] = decodeURIComponent(location.hash.slice(1) || "inicio").split("/");
  if (name === "resumen" || name === "forma") name = "seguimiento"; // las pestañas de antes de la 0.11
  const tab = App.tabs[name] ? name : "inicio";
  for (const el of document.querySelectorAll("main.tab")) el.hidden = el.id !== `tab-${tab}`;
  for (const a of document.querySelectorAll("#tabs a")) {
    a.classList.toggle("active", a.dataset.tab === tab);
    if (a.dataset.tab === tab) a.scrollIntoView({ block: "nearest", inline: "nearest" }); // en ventanas estrechas el menú no cabe
  }
  App.current = tab;
  App.tabs[tab].show(arg || null);
}
window.addEventListener("hashchange", route);

// ---------- guía de primera vez ------------------------------------------------------------------
// Tres pasos (actividades, primer segmento, emparejar el Karoo) mientras falte alguno. Se puede
// ocultar; vuelve si falta algo y no se ha ocultado. Se repasa al cambiar de pestaña.
async function refreshSetup() {
  const box = $("setupGuide");
  let st;
  try { st = await api("GET", "/api/setup"); } catch { return; }
  const steps = [
    { done: st.activities > 0, tab: "actividades",
      title: t("Añade tus actividades", "Add your activities"),
      text: t("Escribe la carpeta donde guardas tus salidas (FIT, GPX o TCX): se copian sin duplicados.",
        "Type the folder where you keep your rides (FIT, GPX or TCX): they are copied without duplicates."),
      button: t("Ir a Actividades", "Go to Activities") },
    { done: st.segments > 0, tab: "crear",
      title: t("Crea tu primer segmento", "Create your first segment"),
      text: t("Abre una ruta, marca el inicio y el final y guárdalo: se buscan tus pasadas solas.",
        "Open a route, mark the start and finish and save it: your efforts are found automatically."),
      button: t("Crear segmentos", "Create segments") },
    { done: st.paired, tab: "exportar",
      title: t("Empareja el Karoo y sincroniza", "Pair the Karoo and sync"),
      text: t("En el Karoo, app Sk-kST → «Emparejar con un PC», y escribe aquí el código. Luego, ⇅ Sincronizar.",
        "On the Karoo, Sk-kST app → “Pair with a PC”, and type the code here. Then ⇅ Sync."),
      button: t("Exportar al Karoo", "Export to Karoo") },
  ];
  let hidden = false;
  try { hidden = localStorage.getItem("skkst-setup-hidden") === "1"; } catch { /* sin almacenamiento */ }
  if (steps.every((s) => s.done) || hidden) { box.hidden = true; return; }
  const next = steps.findIndex((s) => !s.done);
  box.innerHTML = `<div class="intro"><h2>${t("Para empezar", "Getting started")}</h2>
      <div class="hint">${t("Tres pasos y tendrás tus segmentos en el Karoo.", "Three steps and your segments will be on the Karoo.")}</div></div>` +
    steps.map((s, i) => `<div class="step ${s.done ? "done" : i === next ? "next" : ""}">
      <span class="num">${s.done ? "✔" : i + 1}</span>
      <div><b>${s.title}</b><p>${s.text}</p>
        ${s.done ? "" : `<button class="${i === next ? "primary" : ""}" data-go="${s.tab}">${s.button}</button>`}</div></div>`).join("") +
    `<button class="icon close" data-hide title="${t("Ocultar la guía", "Hide the guide")}">✕</button>`;
  box.hidden = false;
  window.dispatchEvent(new Event("resize")); // los mapas recalculan su tamaño
}
$("setupGuide").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.go) return go(b.dataset.go);
  if (b.dataset.hide !== undefined) {
    try { localStorage.setItem("skkst-setup-hidden", "1"); } catch { /* sin almacenamiento */ }
    $("setupGuide").hidden = true;
    window.dispatchEvent(new Event("resize"));
  }
});
window.addEventListener("hashchange", refreshSetup);
App.onSegments(() => refreshSetup());
const go = (hash) => { if (location.hash === "#" + hash) route(); else location.hash = hash; };

window.addEventListener("load", async () => {
  try {
    const info = await api("GET", "/api/info");
    $("libinfo").textContent = `v${info.version} · ${info.library}`;
    api("GET", "/api/update").then((u) => { // aviso de versión nueva (consulta GitHub; sin conexión no pasa nada)
      if (!u.newer) return;
      const b = $("updateBanner");
      b.href = u.url; b.textContent = t(`⬆ Nueva versión ${u.latest} disponible`, `⬆ New version ${u.latest} available`); b.hidden = false;
    }).catch(() => {});
    await App.loadSegments();
  } catch (e) { toast(t("No se pudo conectar con el servidor: ", "Could not connect to the server: ") + e.message, true); }
  route();
});

// Tema claro, oscuro o automático. Las gráficas pintadas toman los colores al dibujarse: un «resize» las repinta.
$("themeSel").value = themeChoice();
const changeTheme = () => { applyTheme(); window.dispatchEvent(new Event("resize")); };
$("themeSel").addEventListener("change", () => {
  try { localStorage.setItem("skkst-theme", $("themeSel").value); } catch { /* sin almacenamiento: vale hasta recargar */ }
  changeTheme();
});
darkSystem.addEventListener("change", changeTheme);

// Botón «Salir»: cierra el programa del PC (el servidor local) y lo dice en la página.
$("quitBtn").addEventListener("click", async () => {
  if (!confirm(t("¿Cerrar Sk-kST? Podrás volver a abrirlo cuando quieras.", "Close Sk-kST? You can open it again whenever you like."))) return;
  try { await api("POST", "/api/quit"); } catch (e) { return toast(e.message, true); }
  document.body.innerHTML = `<div class="closed"><h2>${t("Sk-kST se ha cerrado", "Sk-kST has closed")}</h2>
    <p class="muted">${t("Ya puedes cerrar esta pestaña. Para volver a usarlo, abre de nuevo el programa.",
      "You can close this tab now. To use it again, open the program again.")}</p></div>`;
});
