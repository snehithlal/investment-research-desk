"use strict";
// "My plan" fills itself from your rules, "Find funds" browses. Also the detailed view of one fund.

const CASE_COLOURS = { poor: "#ffa47f", typical: "#2fd39a", good: "#6aa8ff", reference: "#b9a3ff" };
const money = (v) => (Math.abs(v) >= 1e5 ? short(v) : rupee(v));
const signed = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + rupee(Math.abs(v));
const named = (node) => { node.classList.add("named"); return node; }; // a table whose second column is text
const plain = (text) => h("p", { class: "muted small" }, text);
const graphsButton = (code) => (code ? h("a", { class: "button", href: "#/scheme/" + code }, "See graphs") : null);
const fundName = (f) => (f.code ? h("a", { href: "#/scheme/" + f.code }, f.name) : h("span", {}, f.name));

function bars(names, series, size, formatter) {
  return chart({ tooltip: { trigger: "axis", valueFormatter: formatter }, legend: { show: series.length > 1, textStyle: { color: "#9faca8" } },
    xAxis: { type: "category", data: names, axisLabel: { interval: 0, width: 90, overflow: "break" } }, yAxis: axis({ type: "value" }),
    series: series.map((s) => Object.assign({ type: "bar" }, s)) }, size);
}

// The poor, middle and good past rates applied to an amount, year by year.
function outcomeView(found, outcome, subject) {
  const years = outcome.years;
  const thin = found.separate < 2.5, high = found.typical > 15;
  // When the past figures cannot be leaned on, the cautious assumption goes first.
  const cases = thin || high ? outcome.cases.slice().sort((a, b) => (b.key === "reference") - (a.key === "reference")) : outcome.cases;
  const out = [h("div", { class: "grid" }, cases.map((c) => stat(c.label, money(c.value), pct(c.rate) + " a year · put in " + money(outcome.put_in), c.value < outcome.put_in ? "bad" : c.key === "typical" ? "good" : "")))];
  if (thin || high) out.push(h("div", { class: "alert" }, "Plan on the " + pct(outcome.cases.find((c) => c.key === "reference").rate, 0) + " figure. "
    + (high ? "The middle past rate of " + pct(found.typical) + " a year is unlikely to carry on for " + years + " years. " : "")
    + (thin ? "The history is short, so even the poor past figure comes from mostly good years." : "")));
  out.push(chart({ tooltip: { trigger: "axis", valueFormatter: (v) => money(v) }, legend: { type: "scroll", textStyle: { color: "#9faca8" } },
    xAxis: { type: "category", data: outcome.put_in_path.map((_, i) => "Year " + i) }, yAxis: axis({ type: "value", axisLabel: { formatter: (v) => money(v) } }),
    series: outcome.cases.map((c) => ({ name: c.label, type: "line", showSymbol: false, data: c.path.map(Math.round), lineStyle: { color: CASE_COLOURS[c.key], type: c.key === "reference" ? "dotted" : "solid" }, itemStyle: { color: CASE_COLOURS[c.key] } }))
      .concat([{ name: "Money put in", type: "line", showSymbol: false, data: outcome.put_in_path, lineStyle: { type: "dashed", color: "#eceeee" }, itemStyle: { color: "#eceeee" } }]) }, "tall"));
  out.push(plain("Taken from " + found.windows + " stretches of " + found.basis_years + " years in " + subject + " between " + found.from + " and " + found.to + ". They overlap: this is only about " + found.separate + " separate stretches. Worst " + pct(found.worst) + ", best " + pct(found.best) + " a year; " + pct(found.loss_share, 0) + " of them lost money."
    + (found.basis_years < years ? " You asked for " + years + " years but the history only supports " + found.basis_years + "-year stretches." : "") + " This describes the past. It is not a forecast or a promise. Tax and exit load are not deducted."));
  return out;
}

function backtestChart(p) {
  return [h("div", { class: "grid" }, stat("Put in", money(p.invested), p.months + " months"), stat("Worth at " + p.to, money(p.value), "gain " + money(p.value - p.invested), p.value < p.invested ? "bad" : "good"), stat("Return (XIRR)", pct(p.xirr), "a year, in the past")),
    lineChart([{ name: "Worth", data: p.path.map((x) => [x[0], Math.round(x[2])]), area: true }, { name: "Money put in", data: p.path.map((x) => [x[0], Math.round(x[1])]), dashed: true, extra: { color: "#eceeee" } }], "tall", { tooltip: { trigger: "axis", valueFormatter: (v) => rupee(v) }, yAxis: axis({ type: "value", axisLabel: { formatter: (v) => money(v) } }) })];
}

// Optional types: tick any number, or none. The tick shows at once; `.set` brings it in line later.
function typeChips(types, ticked, onChange) {
  let now = [];
  const pick = (keys) => { el.set(keys); return onChange(keys); };
  const buttons = types.map((t) => h("button", { type: "button", class: "type", title: t.about, onclick: attempt(() => pick(now.includes(t.key) ? now.filter((k) => k !== t.key) : now.concat(t.key))) }, t.label));
  const clear = h("button", { type: "button", class: "link", onclick: attempt(() => pick([])) }, "Clear");
  const el = h("div", { class: "row types", role: "group", "aria-label": "Types, optional" }, buttons, clear);
  el.set = (keys) => {
    now = keys.slice();
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", now.includes(types[i].key) ? "true" : "false"));
    clear.classList.toggle("gone", !now.length);
  };
  el.set(ticked);
  return el;
}

const figures = (f, window) => (f && f.window_return !== null && f.window_return !== undefined
  ? window + " years: " + pct(f.window_return) + " a year · weakest 3 years: " + pct(f.rolling_worst) + " a year · worst fall: " + pct(f.worst_fall)
  : null);

// "Change fund": the leading funds of this part, so nothing has to be searched for or added.
function swapControl(s, d, reload) {
  if (!s.options.length) return null;
  const select = h("select", { "aria-label": "Change the " + s.label + " fund" },
    h("option", { value: "" }, "Choose for me (automatic)"),
    s.options.map((f) => h("option", { value: f.code }, (f.rank ? f.rank + ". " : "") + f.name + " · " + pct(f.window_return) + (f.yours ? " (you pay into this)" : ""))));
  if (s.chosen) {
    if (!s.options.some((f) => f.code === s.pick.code)) select.append(h("option", { value: s.pick.code }, s.pick.name));
    select.value = s.pick.code;
  }
  select.addEventListener("change", attempt(async () => { await api("/api/guide/choice", { method: "PUT", json: { part: s.key, code: select.value || null } }); await reload(); }));
  return h("label", { class: "swap" }, "Change fund", select);
}

function planParts(d, reload) {
  return d.slots.map((s) => {
    const p = s.pick;
    const main = h("div", { class: "part-main" },
      h("div", { class: "muted small" }, s.label + " · " + pct(s.percent, 0), s.chosen ? h("span", { class: "chip" }, "your choice") : null),
      p ? h("div", { class: "part-name" }, fundName(p)) : h("div", { class: "muted" }, s.pending ? "Collecting data: waiting for returns of " + s.pending + " of " + s.total + " funds" : "No fund here has " + d.window + " years of history yet"),
      p ? h("div", { class: "muted small" }, s.reason) : null,
      s.yours ? h("div", { class: "muted small" }, "Your fund here: ", fundName(s.yours), " ranks " + s.yours.rank + " of " + s.compared + ".") : null,
      p && figures(p, d.window) ? h("div", { class: "small" }, figures(p, d.window)) : null,
      swapControl(s, d, reload));
    return h("div", { class: "part" }, main, h("div", { class: "part-side" }, h("div", { class: "big" }, rupee(s.monthly)), h("div", { class: "muted small" }, "a month"), p ? graphsButton(p.code) : null));
  });
}

function outlookCard(d) {
  const m = d.mix;
  if (!m) return null;
  const title = "What it could become in " + d.horizon + (d.horizon === 1 ? " year" : " years");
  if (!m.range) return card(title,
    h("p", {}, "These funds share only " + m.years_shared + " years of history, too little for a fair range."),
    h("div", { class: "grid" }, stat("You put in", money(m.cautious.put_in)), stat("If it earns " + m.cautious.rate + "% a year", money(m.cautious.value), "an assumption, not a promise")));
  return card(title, outcomeView(m.range, m.outcome, "this mix of funds"),
    m.stand_ins.map((x) => plain(x.for + " is too young for a fair range, so " + x.used + " (same type) stands in for it in these figures.")),
    plain("Worst fall of this mix in the history used: " + pct(m.worst_fall) + "."));
}

function compareCard(d) {
  if (!d.active.length) return card("Your running SIPs", h("p", { class: "muted" }, "No running SIP is recorded, so there is nothing to compare with."), h("div", {}, h("a", { class: "button", href: "#/funds" }, "Go to My funds")));
  if (!d.changes.length) return null;
  return card("Compared with your running SIPs (" + rupee(d.running) + " a month)",
    table(["Fund", "Now", "In this plan", "Difference"], d.changes.map((c) => [h("div", {}, fundName(c), h("div", { class: "muted small" }, c.label)), rupee(c.now), rupee(c.rules), signed(c.change)])),
    d.parts.length ? plain("You ticked only some types, so your other SIPs show as not in this plan. That is not a reason to stop them.") : null,
    plain("Nothing changes on Groww unless you do it there. A difference is not a reason on its own to switch: selling can cost tax and exit load, and rankings change from month to month."));
}

// A section that stays open when the page refreshes itself.
const openSections = new Set();
function section(title, ...children) {
  const el = h("details", { class: "card", open: openSections.has(title) }, h("summary", {}, title), ...children);
  el.addEventListener("toggle", () => (el.open ? openSections.add(title) : openSections.delete(title)));
  return el;
}

function detailSections(d, reload, save) {
  const picked = d.slots.filter((s) => s.pick);
  const more = [];
  if (picked.length) more.push(h("div", { class: "wide" },
    card("How the money is split", chart({ tooltip: { trigger: "item", valueFormatter: (v) => rupee(v) }, series: [{ type: "pie", radius: ["46%", "70%"], label: { color: "#eceeee" }, data: picked.map((s) => ({ name: s.label, value: s.monthly })) }] }, "tall")),
    card("Each fund against the middle of its type, " + d.window + " years", bars(picked.map((s) => s.label), [
      { name: "Fund in the plan", data: picked.map((s) => (s.pick.window_return === null ? null : +s.pick.window_return.toFixed(1))) },
      { name: "Middle fund", data: picked.map((s) => (s.typical.window_return === undefined ? null : +s.typical.window_return.toFixed(1))) }], "tall", (v) => pct(v)), plain("Return a year. A fund picked for a good past will always look good here."))));
  if (d.mix && d.mix.backtest) more.push(card("If you had run this plan as SIPs since " + d.mix.backtest.from, backtestChart(d.mix.backtest), plain("These funds were chosen knowing how they did, so this flatters them.")));
  if (d.active.length) {
    const ranked = d.active.filter((f) => f.standing && f.standing.figures && f.standing.figures.window_return !== null);
    more.push(card("How your running SIP funds rank",
      table(["Your fund", "₹ a month", "Rank in its type", d.window + "Y a year", "Worst fall", ""], d.active.map((f) => {
        const s = f.standing, x = (s && s.figures) || {};
        const rank = !s ? "Not found in the AMFI list" : s.rank ? s.rank + " of " + s.of : s.pending ? "waiting for data" : s.why || "—";
        return [fundName(f), rupee(f.sip), rank, pct(x.window_return), pct(x.worst_fall), graphsButton(f.code)];
      })),
      ranked.length ? bars(ranked.map((f) => f.name), [{ name: "Your fund", data: ranked.map((f) => +f.standing.figures.window_return.toFixed(1)) }, { name: "Middle of its type", data: ranked.map((f) => (f.standing.typical.window_return === undefined ? null : +f.standing.typical.window_return.toFixed(1))) }], "tall", (v) => pct(v)) : null));
  }
  return [more.length ? section("Charts and more detail", ...more) : null, rulesBox(d, reload, save)];
}

function planResults(d, reload, save) {
  const total = d.slots.reduce((a, s) => a + s.monthly, 0);
  return [
    d.waiting.length ? card("Still collecting data", h("p", {}, d.waiting.length + " funds are not downloaded yet. The app fetches them by itself and fills in below.")) : null,
    d.cautions.map((c) => h("div", { class: "alert" }, c)),
    card("Your plan: " + rupee(d.monthly) + " a month", d.slots.length ? planParts(d, reload) : empty("Enter a monthly amount above."),
      d.slots.length ? h("div", { class: "part total" }, h("strong", {}, "Total"), h("strong", {}, rupee(total) + " a month")) : null,
      plain("Before putting money in, check each fund on Groww for expense ratio, exit load, holdings and a change of fund manager. The app does not know these.")),
    outlookCard(d), compareCard(d), ...detailSections(d, reload, save)].flat().filter(Boolean);
}

async function noList() {
  const get = attempt(async () => { await api("/api/explore/refresh", { method: "POST" }); route(); });
  if (!tried.has("catalogue")) { tried.add("catalogue"); setTimeout(get, 0); }
  return card("Getting the fund list", h("p", {}, "It downloads by itself and takes a few seconds."), h("div", {}, h("button", { type: "button", onclick: get }, "Try again")));
}

// The first screen. It fills itself in; every control on it is optional.
async function guidePage() {
  const info = await api("/api/explore/categories");
  const head = [h("h1", {}, "My plan"), h("p", { class: "muted" }, "Filled in for you from your running SIPs and your rules. Nothing to add. This is arithmetic on past data, not advice from a licensed adviser, and no return is promised."), autoBox()];
  if (!info.total) return head.concat(await noList());

  const monthly = h("input", { type: "number", min: 0, step: 500, required: true });
  const years = h("input", { type: "number", min: 1, max: 40, class: "tiny", required: true });
  const chips = h("div", { class: "stack-small" });
  const progress = h("div", {}), results = h("div", { class: "stack fades" }, placeholders(3));
  let timer = null, shown = "", current = null, types = null, asked = 0, saves = 0, queue = Promise.resolve();

  const draw = (d, fill) => {
    const first = !shown;
    current = d;
    if (fill || first) { monthly.value = Math.round(d.monthly); years.value = d.horizon; }
    if (!types) {
      types = typeChips(d.types, d.parts, (parts) => save({ types: parts }));
      chips.replaceChildren(plain("Only want some types? Optional: tick one or more. With nothing ticked, the plan decides for you."), types);
    } else types.set(d.parts);
    const next = JSON.stringify(d);
    if (next === shown) return; // redraw only when something changed, so charts do not flicker
    shown = next;
    results.replaceChildren(...planResults(d, reload, save));
    if (results.isConnected) { disposeCharts(); enter(results, first ? 0 : 0.35); }
  };

  const load = attempt(async (fill) => {
    clearTimeout(timer);
    const mine = ++asked;
    const d = await api("/api/guide");
    if (mine !== asked) return; // a newer request is on its way
    remembered.plan = d;
    draw(d, fill === true);
    if (!d.waiting.length) progress.replaceChildren();
    else if (!tried.has("guide")) { tried.add("guide"); setTimeout(fetchIfIdle, 0); }
    if (d.waiting.length) timer = setTimeout(() => { if (results.isConnected) load(); }, 20000);
  });
  const reload = async (fill) => {
    const done = busy(results);
    try { await load(fill); } finally { done(); }
  };

  // Saves go out one at a time and only the last one redraws, so quick ticks never fight each other.
  const save = async (changes) => {
    if (!current) return;
    const typed = monthly.value === "" ? null : +monthly.value;
    const body = Object.assign({ monthly: current.running && typed === current.running ? null : typed, years: +years.value || 10, keep: current.keep, types: current.parts }, changes);
    current = Object.assign({}, current, { parts: body.types, keep: body.keep });
    const mine = ++saves;
    asked += 1; // whatever is being loaded now is already out of date
    const done = busy(results);
    try {
      queue = queue.catch(() => {}).then(() => api("/api/guide/view", { method: "PUT", json: body }));
      await queue;
      if (mine === saves) await load(true);
    } finally { done(mine !== saves); }
  };

  // If the update job is already working it fetches these first, so do not download them twice.
  const fetchIfIdle = attempt(async () => {
    if ((await api("/api/auto/status")).running) { tried.delete("guide"); return; }
    await waitForIdle(progress);
    if (!progress.isConnected) return;
    await api("/api/guide/load", { method: "POST" });
    await waitForDownload(progress, null);
    if (progress.isConnected) await load();
  });

  if (remembered.plan) draw(remembered.plan, true);
  setTimeout(load, 0);
  return head.concat(
    card(null, h("form", { class: "row", onsubmit: attempt(() => save({})) }, field("Monthly ₹", monthly), field("Years until you need the money", years), h("button", { class: "primary", type: "submit" }, "Update")), chips),
    progress, results);
}

function rulesBox(d, reload, save) {
  const inputs = {};
  const labels = { nifty: "Large cap", flexi: "Flexi cap", mid: "Mid cap", small: "Small cap" };
  for (const k of Object.keys(labels)) inputs[k] = h("input", { type: "number", min: 0, max: 100, step: 5, value: d.split[k], class: "tiny" });
  const keep = h("input", { type: "checkbox" });
  keep.checked = d.keep;
  keep.addEventListener("change", attempt(() => save({ keep: keep.checked })));
  return section("How this plan is made, and how to change the rules",
    h("ul", {}, d.notes.map((n) => h("li", {}, n)),
      h("li", {}, "Large cap here means Nifty 50 index funds."),
      h("li", {}, "In each type, funds are compared over " + d.window + " years and scored with the weights under More, All categories."),
      h("li", {}, "A debt fund that moved more than 1% in a single day in those years is not picked: that usually means a bond default or a recovery."),
      h("li", {}, "Change the target mix under More, Data and backup. Direct stocks are not part of this plan.")),
    h("label", { class: "check" }, keep, "Keep a fund I already pay into if it ranks in the top third"),
    h("p", {}, "How the equity money is divided, % (an example split; must add to 100):"),
    h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/guide/split", { method: "PUT", json: Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, +i.value || 0])) }); toast("Saved"); await reload(); }) },
      Object.entries(labels).map(([k, label]) => field(label, inputs[k])), h("button", { type: "submit" }, "Save split")));
}

// Search any fund, or look at the leaders. Ticking types is optional.
const findState = { text: "", types: [] };
async function findPage() {
  const info = await api("/api/explore/categories");
  const head = [h("h1", {}, "Find funds"), h("p", { class: "muted" }, "Type a name, or just look at the leaders below. Rankings use past NAVs and your weights. They are not recommendations.")];
  if (!info.total) return head.concat(autoBox(), await noList());

  const text = h("input", { type: "search", placeholder: "Type a fund name, for example parag parikh", class: "long", "aria-label": "Fund name", value: findState.text });
  const chips = h("div", { class: "chips-space" }), found = h("div", {}), leaders = h("div", { class: "stack fades" }, placeholders(2));
  let timer = null, types = null, asked = 0, searched = 0, shown = "", typing = null;

  const search = attempt(async () => {
    clearTimeout(typing);
    findState.text = text.value.trim();
    const mine = ++searched;
    if (findState.text.length < 2) { found.replaceChildren(findState.text ? plain("Type at least two letters.") : ""); return; }
    const list = await api("/api/explore/search?" + new URLSearchParams({ q: findState.text, types: findState.types.join(",") }));
    if (mine !== searched) return;
    found.replaceChildren(list.length ? table(["Fund", "Type", ""], list.slice(0, 15).map((s) => [fundLink(s), shortCategory(s.category), graphsButton(s.code)])) : empty(findState.types.length ? "No fund of the ticked types matches. Clear the ticks to search everything." : "No fund matches."));
  });
  // Results follow the typing.
  text.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(search, 250); });

  const draw = (d) => {
    if (!types) {
      types = typeChips(d.types, findState.types, async (next) => { findState.types = next; await Promise.all([load(), search()]); });
      chips.replaceChildren(types);
    }
    const next = JSON.stringify(d.parts);
    if (next === shown) return;
    const first = !shown;
    shown = next;
    leaders.replaceChildren(h("h2", {}, "Leading funds"), h("div", { class: "wide" }, d.parts.map((p) => card(p.label, plain(p.about),
      p.pending ? h("p", { class: "muted" }, "Collecting data: waiting for " + p.pending + " of " + p.total + " funds.") : p.top.length ? p.top.map((f) => h("div", { class: "part" }, h("div", { class: "part-main" }, h("div", { class: "part-name" }, f.rank + ". ", fundName(f)), h("div", { class: "small muted" }, figures(f, 5))), h("div", { class: "part-side" }, graphsButton(f.code)))) : empty("Not enough history to rank."),
      p.compared ? plain(p.compared + " funds compared.") : null))));
    if (leaders.isConnected) enter(leaders, first ? 0 : 0.35);
  };

  const load = attempt(async () => {
    clearTimeout(timer);
    const mine = ++asked, key = findState.types.slice().sort().join(",");
    const known = remembered.leaders.get(key);
    if (known) draw(known);
    const done = busy(leaders);
    try {
      const d = await api("/api/guide/leaders?" + new URLSearchParams({ types: key }));
      remembered.leaders.set(key, d);
      if (mine !== asked) return;
      draw(d);
      if (d.parts.some((p) => p.pending)) timer = setTimeout(() => { if (leaders.isConnected) load(); }, 20000);
    } finally { done(mine !== asked); }
  });

  const known = remembered.leaders.get(findState.types.slice().sort().join(","));
  if (known) draw(known);
  setTimeout(async () => { await load(); if (findState.text) await search(); }, 0);
  return head.concat(
    card(null, h("form", { class: "row", onsubmit: search }, field("Fund", text), h("button", { class: "primary", type: "submit" }, "Search")), plain("Types (optional):"), chips, found),
    leaders,
    plain("Looking for something else, such as ELSS or sector funds? Open More, then All categories."));
}

// The detailed view on a fund's own page.
const outlookState = { monthly: 5000, lump: 0, years: 5 };
function outlookSection(code, planSpot) {
  const monthly = h("input", { type: "number", min: 0, step: 500, value: outlookState.monthly });
  const lump = h("input", { type: "number", min: 0, step: 10000, value: outlookState.lump });
  const years = h("input", { type: "number", min: 1, max: 40, value: outlookState.years, class: "tiny" });
  const results = h("div", { class: "stack fades" }, placeholders(2));
  let asked = 0, drawn = false;
  const load = attempt(async () => {
    Object.assign(outlookState, { monthly: +monthly.value || 0, lump: +lump.value || 0, years: +years.value || 5 });
    const mine = ++asked, done = busy(results);
    let d;
    try { d = await api("/api/explore/fund/" + code + "/outlook?" + new URLSearchParams(outlookState)); } finally { done(mine !== asked); }
    if (mine !== asked) return;
    if (!d.available) { results.replaceChildren(); return; }
    if (planSpot && d.part) planSpot.replaceChildren(h("button", { type: "button", class: d.chosen ? "" : "primary", onclick: attempt(async () => {
      const r = await api("/api/guide/choice", { method: "PUT", json: { part: d.part.key, code: d.chosen ? null : code } });
      toast(d.chosen ? "My plan chooses the " + d.part.label + " fund by itself again."
        : r.in_plan ? "My plan now uses this as its " + d.part.label + " fund."
        : "Saved. Your plan puts nothing into " + d.part.label + " right now. Tick " + d.part.label + " on My plan to include it.");
      await load();
    }) }, d.chosen ? "Stop using it in my plan" : "Use in my plan (" + d.part.label + ")"));
    const out = [], s = d.standing;
    out.push(h("div", { class: "note" }, s.rank ? "Ranks " + s.rank + " of " + s.of + " in " + s.group.split(" - ").slice(-1)[0] + " over 5 years, on your weights." : s.pending ? "Its rank appears once " + s.pending + " more funds in its group are downloaded." : "Not ranked: it needs 5 years of history and other funds to compare with."));
    if (d.range && d.range.basis_years < Math.min(outlookState.years, 5)) out.push(h("div", { class: "alert" }, "This fund is young. The range below comes from only " + d.range.basis_years + "-year stretches, mostly in good years, so it is likely to look better than " + outlookState.years + " years will."));
    out.push(card("What you could expect: " + money(outlookState.monthly) + " a month" + (outlookState.lump ? " and " + money(outlookState.lump) + " now" : "") + ", " + outlookState.years + " years",
      d.range ? outcomeView(d.range, d.outcome, "this fund") : empty("This fund is too young for a sensible range. See what it has done so far below.")));
    if (d.backtest) out.push(card("If you had put " + money(outlookState.monthly) + " a month into it since " + d.backtest.from, backtestChart(d.backtest)));
    if (d.calendar.length) out.push(card("Return in each calendar year", bars(d.calendar.map((y) => y.year + (y.partial ? " so far" : "")), [{ name: "Return", data: d.calendar.map((y) => ({ value: +y.return.toFixed(1), itemStyle: { color: y.return < 0 ? "#ffa47f" : "#2fd39a" } })) }], "tall", (v) => pct(v))));
    const roll = [["1", "1 year"], ["3", "3 years"], ["5", "5 years"]].filter(([k]) => d.rolling[k].length >= 12); // a few points are not a trend
    if (roll.length) out.push(card("Return a year over the stretch ending each month", lineChart(roll.map(([k, label]) => ({ name: label, data: d.rolling[k].map((x) => [x[0], +x[1].toFixed(1)]) })), "tall", { tooltip: { trigger: "axis", valueFormatter: (v) => pct(v) }, legend: { selected: { "1 year": roll.length === 1 }, textStyle: { color: "#9faca8" } } }), plain("Click a name above the chart to show or hide it. A line below zero means money was lost over that stretch.")));
    if (d.compare) out.push(card("100 put in five years ago (or at launch): this fund and the middle of its group",
      lineChart([{ name: "This fund", data: d.compare.fund.map((x) => [x[0], +x[1].toFixed(1)]) }].concat(d.compare.middle ? [{ name: "Middle of " + d.compare.count + " funds", data: d.compare.middle.map((x) => [x[0], +x[1].toFixed(1)]), dashed: true }] : []), "tall")));
    results.replaceChildren(...out);
    disposeCharts();
    enter(results, drawn ? 0.35 : 0);
    drawn = true;
  });
  setTimeout(load, 0);
  return [card("Try an amount", h("form", { class: "row", onsubmit: load }, field("Monthly ₹", monthly), field("One-time ₹", lump), field("Years", years), h("button", { class: "primary", type: "submit" }, "Show"))), results];
}
