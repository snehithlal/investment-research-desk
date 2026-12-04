"use strict";
// Small helpers. All text goes in through textContent, so imported strings cannot inject HTML.
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else if (key === "value") el.value = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

const rupee = (v) => (v === null || v === undefined ? "—" : "₹" + Math.round(v).toLocaleString("en-IN"));
const price = (v) => (v === null || v === undefined ? "—" : "₹" + v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));
const short = (v) => (v >= 1e7 ? "₹" + (v / 1e7).toFixed(2) + "\u00a0Cr" : "₹" + (v / 1e5).toFixed(1) + "\u00a0L");
const num = (v, d = 2) => (v === null || v === undefined ? "—" : Number(v).toFixed(d));
const pct = (v, d = 1) => (v === null || v === undefined ? "—" : Number(v).toFixed(d) + "%");

function toast(message) {
  const box = h("div", {}, message);
  document.getElementById("toast").append(box);
  setTimeout(() => box.remove(), 7000);
}

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: { "X-Research-Desk": "1" } };
  if (options.json !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(options.json); }
  if (options.form) init.body = options.form;
  const response = await fetch(path, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.loc.slice(-1)[0] + ": " + d.msg).join("; ") : body.detail;
    throw new Error(detail || "Request failed (" + response.status + ")");
  }
  return body;
}

// Run an action, show errors as a toast instead of failing silently.
const attempt = (fn) => async (event) => {
  if (event && event.preventDefault) event.preventDefault();
  try { await fn(event); } catch (error) { toast(error.message); }
};

// ---- Smoothness -----------------------------------------------------------

const calm = matchMedia("(prefers-reduced-motion: reduce)");
// New content eases in. `from` is the starting opacity: 0 for a new screen, higher for an update.
function enter(el, from = 0) {
  if (!calm.matches && el.animate) el.animate([{ opacity: from, transform: from ? "none" : "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 220, easing: "ease-out" });
}
// Dim something while it is being worked out, but only if that takes long enough to notice.
function busy(el) {
  const timer = setTimeout(() => el.classList.add("busy"), 120);
  return (keep) => { clearTimeout(timer); if (!keep) el.classList.remove("busy"); };
}
// Grey blocks that hold the space until the first answer arrives.
const placeholders = (count) => h("div", { class: "stack", "aria-hidden": "true" }, Array.from({ length: count }, () => h("div", { class: "placeholder" })));
// The last answers, so that a screen you return to shows at once and then refreshes quietly.
const remembered = { plan: null, leaders: new Map(), status: "" };

// Charts are created once their box is on screen with a width, and freed once removed.
const charts = new Map(); // element -> { instance, observer }
function chart(option, size) {
  const el = h("div", { class: "chart " + (size || "") });
  const entry = { instance: null, observer: null };
  entry.observer = new ResizeObserver(() => {
    if (!el.isConnected || !el.clientWidth) return;
    if (entry.instance) { entry.instance.resize(); return; }
    entry.instance = echarts.init(el, null, { renderer: "canvas" });
    const tooltip = { trigger: "axis", backgroundColor: "#232a2c", borderColor: "#3a4446", textStyle: { color: "#eceeee" }, confine: true };
    const legend = { textStyle: { color: "#9faca8" } };
    entry.instance.setOption(Object.assign({
      backgroundColor: "transparent", color: ["#2fd39a", "#6aa8ff", "#b9a3ff", "#f5b84b", "#ffa47f"],
      textStyle: { color: "#9faca8" }, grid: { left: 8, right: 12, top: 36, bottom: 8, containLabel: true },
    }, option, { tooltip: Object.assign(tooltip, option.tooltip), legend: Object.assign(legend, option.legend) }));
  });
  charts.set(el, entry);
  entry.observer.observe(el);
  return el;
}
function disposeCharts() {
  for (const [el, entry] of charts) {
    if (el.isConnected) continue;
    entry.observer.disconnect();
    if (entry.instance) entry.instance.dispose();
    charts.delete(el);
  }
}

const axis = (extra) => Object.assign({ axisLine: { lineStyle: { color: "#3a4446" } }, splitLine: { lineStyle: { color: "#2a3133" } } }, extra);
function lineChart(series, size, extra) {
  // series: [{name, data:[[date,value]], dashed, area}]
  return chart(Object.assign({
    xAxis: axis({ type: "time" }), yAxis: axis({ type: "value", scale: true }),
    series: series.map((s) => Object.assign({ name: s.name, type: "line", showSymbol: false, data: s.data,
      lineStyle: { width: 2, type: s.dashed ? "dashed" : "solid" }, areaStyle: s.area ? { opacity: 0.12 } : undefined }, s.extra || {})),
  }, extra || {}), size);
}

const card = (title, ...children) => h("section", { class: "card" }, title ? h("h2", {}, title) : null, ...children);
const stat = (label, value, note, tone) => h("div", { class: "card" }, h("div", { class: "muted" }, label), h("div", { class: "big " + (tone || "") }, value), note ? h("div", { class: "muted small" }, note) : null);
const empty = (text) => h("div", { class: "empty" }, text);
const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, c)))))));
const field = (label, input) => h("label", {}, label, input);
function growwButton(item) {
  const fallback = "https://groww.in/" + (item.kind === "mf" ? "mutual-funds" : "stocks");
  return h("a", { class: "button " + (item.groww_url ? "primary" : ""), href: item.groww_url || fallback, target: "_blank", rel: "noopener" }, item.groww_url ? "Open in Groww" : "Find on Groww");
}
