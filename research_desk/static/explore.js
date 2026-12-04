"use strict";
// All categories, one fund, and your own mix. Rankings and checks are arithmetic, not advice.

const WEIGHT_LABELS = { rolling_median: "Typical 3-year return", rolling_worst: "Weakest 3-year stretch", window_return: "Return over the period", worst_fall: "Smaller worst fall", volatility: "Steadier (low swings)" };
const CLASS_LABELS = { equity_fund: "Equity", hybrid: "Hybrid", debt_fund: "Debt", metal_fund: "Gold and silver" };
const picks = { category: "", window: 5, query: "", unstated: false, search: "" };
const tried = new Set();

const shortCategory = (c) => c.split(" - ").slice(-1)[0];
const planStatusChip = (s) => (s.plan_status === "unstated" ? h("span", { class: "chip unknown", title: "AMFI leaves Plan and Option blank. Check the ISIN." }, "plan not stated") : null);

async function toggleBasket(code, done) {
  const items = (await api("/api/explore/basket")).map((b) => ({ code: b.code, monthly: b.monthly }));
  if (items.some((i) => i.code === code)) { toast("Already in your mix"); return; }
  items.push({ code, monthly: 5000 });
  await api("/api/explore/basket", { method: "PUT", json: { items } });
  toast("Added to your mix with ₹5,000 a month. See More, then Try your own mix.");
  if (done) done();
}
const addButton = (code) => h("button", { type: "button", onclick: attempt(() => toggleBasket(code)) }, "Add to mix");
const fundLink = (s) => h("div", {}, h("a", { href: "#/scheme/" + s.code }, s.name), h("div", { class: "muted small" }, s.fund_house || ""), planStatusChip(s));

const STEP_LABELS = { fund_nav_latest: "today's fund NAVs", fund_nav_history: "history for your funds", explorer_returns: "returns for all funds", index_closes: "market index files", stock_prices: "stock price files", market_breadth: "market breadth" };
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const when = (stamp) => new Date(stamp).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function autoText(s) {
  const ready = s.funds ? " Returns ready for " + s.ready.toLocaleString("en-IN") + " of " + s.funds.toLocaleString("en-IN") + " funds." : "";
  if (s.running) return "Updating now: " + (STEP_LABELS[s.step] || s.step) + (s.step === "explorer_returns" && s.progress.total ? " (" + s.progress.done + " of " + s.progress.total + ")" : "") + ". You can keep using the app." + ready;
  if (!s.enabled) return "The update job is not running. Start everything with: bash start.sh." + ready;
  if (!s.last_finished) return "Automatic updates are on. The first one is about to start." + ready;
  if (s.last_status !== "ok") return "The update at " + when(s.last_finished) + " had a problem. It tries again within an hour; details are under Data and backup." + ready;
  return "Automatic updates are on. Last update: " + when(s.last_finished) + "." + ready;
}

// A status line that keeps itself current while it is on screen.
function autoBox() {
  const box = h("div", { class: "note", role: "status" }, remembered.status || "Checking automatic updates…");
  const follow = async () => {
    let s = null;
    try { s = await api("/api/auto/status"); remembered.status = autoText(s); if (box.textContent !== remembered.status) box.textContent = remembered.status; }
    catch (error) { box.textContent = "The app is not responding. Reload this page in a minute."; }
    if (box.isConnected) setTimeout(follow, 5000);
  };
  setTimeout(follow, 0);
  return box;
}

async function waitForIdle(box) {
  while (box.isConnected && (await api("/api/explore/status")).running) {
    box.replaceChildren(h("div", { class: "note" }, "Waiting for another download to finish…"));
    await pause(1500);
  }
}

async function waitForDownload(box, then) {
  for (;;) {
    const s = await api("/api/explore/status");
    if (!box.isConnected) return;
    box.replaceChildren(h("div", { class: "note" }, s.running ? "Downloading NAV history: " + s.done + " of " + s.total + " funds…" : "Download finished" + (s.failed ? ", " + s.failed + " failed. " + s.error : ".")));
    if (!s.running) { if (then && !(s.total && s.failed >= s.total)) then(); return; }
    await pause(1500);
  }
}

async function explorer() {
  const info = await api("/api/explore/categories");
  const head = [h("h1", {}, "All categories"), h("p", { class: "muted" }, "Every open-ended Direct Growth fund in the AMFI list. Rankings follow the weights you set and use past NAVs only. They are not recommendations, and past returns do not predict future ones.")];
  if (!info.total) {
    const get = attempt(async () => { await api("/api/explore/refresh", { method: "POST" }); route(); });
    if (!tried.has("catalogue")) { tried.add("catalogue"); setTimeout(get, 0); }
    return head.concat(autoBox(), card("Getting the fund list", h("p", {}, "It downloads by itself and takes a few seconds."), h("div", {}, h("button", { type: "button", onclick: get }, "Try again"))));
  }

  const found = h("div", {});
  const text = h("input", { type: "search", placeholder: "Fund name, fund house or ISIN", class: "long", value: picks.search, "aria-label": "Search funds" });
  const runSearch = attempt(async () => {
    picks.search = text.value.trim();
    if (picks.search.length < 2) { found.replaceChildren(h("p", { class: "muted small" }, "Type at least two letters.")); return; }
    const list = await api("/api/explore/search?" + new URLSearchParams({ q: picks.search }));
    found.replaceChildren(list.length ? table(["Fund", "Category", "NAV", "", ""], list.map((s) => [fundLink(s), shortCategory(s.category), price(s.nav), h("a", { class: "button", href: "#/scheme/" + s.code }, "See returns"), addButton(s.code)])) : empty("No fund matches."));
  });

  const category = h("select", { "aria-label": "Category" }, h("option", { value: "" }, "Choose a category"), info.categories.map((c) => h("option", { value: c.name }, c.name + " (" + c.count + ")")));
  category.value = picks.category;
  const span = h("select", {}, info.windows.map((w) => h("option", { value: w }, w + " years")));
  span.value = picks.window;
  const filter = h("input", { value: picks.query, placeholder: "e.g. nifty 50" });
  const unstated = h("input", { type: "checkbox" });
  unstated.checked = picks.unstated;
  const weights = {};
  for (const key of Object.keys(WEIGHT_LABELS)) weights[key] = h("input", { type: "number", min: 0, max: 100, step: 5, value: info.weights[key], class: "tiny" });
  const progress = h("div", {}), results = h("div", { class: "stack" });
  const body = () => ({ category: category.value, window: +span.value, query: filter.value.trim(), unstated: unstated.checked, weights: Object.fromEntries(Object.entries(weights).map(([k, i]) => [k, +i.value || 0])) });

  const show = attempt(async () => {
    Object.assign(picks, { category: category.value, window: +span.value, query: filter.value.trim(), unstated: unstated.checked });
    if (!category.value) throw new Error("Choose a category");
    const r = await api("/api/explore/rank", { method: "POST", json: body() });
    const out = [];
    if (r.pending) {
      const b = body(), key = ["rank", b.category, b.query, b.unstated].join("|"), first = !tried.has(key);
      const get = attempt(async () => {
        await waitForIdle(progress);
        if (!progress.isConnected) return;
        await api("/api/explore/load", { method: "POST", json: { category: b.category, query: b.query, unstated: b.unstated } });
        await waitForDownload(progress, null);
        if (progress.isConnected) await show();
      });
      out.push(card(null, h("p", {}, (first ? "Getting returns for " : "Returns are not yet available for ") + r.pending + " of " + r.total + " funds." + (r.ranked.length ? " The ranking below leaves them out for now." : "")),
        first ? null : h("div", {}, h("button", { type: "button", onclick: get }, "Try again"))));
      if (first) { tried.add(key); setTimeout(get, 0); }
    }
    if (r.ranked.length) {
      out.push(h("h2", {}, "Shortlist on your weights"));
      out.push(h("div", { class: "grid" }, r.ranked.slice(0, 3).map((f) => h("div", { class: "card" }, h("div", { class: "muted" }, "No. " + f.rank + " · score " + Math.round(f.score) + " of 100"), h("a", { href: "#/scheme/" + f.code }, f.name), h("ul", { class: "small" }, f.reasons.map((x) => h("li", {}, x))), planStatusChip(f), h("div", {}, addButton(f.code))))));
      out.push(card("All " + r.ranked.length + " compared over " + r.window + " years", table(["Fund", "Score", r.window + "Y a year", "Typical 3Y", "Weakest 3Y", "Worst fall", "Swings", "1Y", ""],
        r.ranked.map((f) => [h("div", { class: "numbered" }, h("span", { class: "muted" }, f.rank + "."), fundLink(f)), Math.round(f.score), pct(f.window_return), pct(f.rolling_median), pct(f.rolling_worst), pct(f.worst_fall), pct(f.volatility), pct(f.y1), addButton(f.code)])),
        h("p", { class: "muted small" }, "Typical 3Y is the middle of every 3-year stretch inside the period; weakest is the lowest of them. Swings is annualised volatility. Expense ratios are not in the AMFI file: check them on Groww before choosing.")));
      out.push(card("Return against worst fall", chart({ tooltip: { trigger: "item", formatter: (p) => p.data.name + "<br>" + p.data.value[1] + "% a year, worst fall " + p.data.value[0] + "%" }, xAxis: axis({ type: "value", scale: true, name: "Worst fall % (right is gentler)", nameLocation: "middle", nameGap: 28 }), yAxis: axis({ type: "value", scale: true, name: "Return % a year", nameTextStyle: { align: "left" } }), grid: { left: 12, right: 24, top: 36, bottom: 36, containLabel: true },
        series: [{ type: "scatter", symbolSize: 12, data: r.ranked.map((f) => ({ name: f.name, value: [+f.worst_fall.toFixed(1), +f.window_return.toFixed(1)], itemStyle: { color: f.rank <= 3 ? "#2fd39a" : "#6aa8ff" } })) }] }, "tall")));
    } else if (!r.pending) out.push(card(null, empty("Nothing to rank here.")));
    if (r.others.length) out.push(h("details", { class: "card" }, h("summary", {}, "Not ranked: " + r.others.length), table(["Fund", "Why", "1Y", "3Y a year", ""], r.others.map((f) => [fundLink(f), f.why, pct(f.y1), pct(f.y3), addButton(f.code)]))));
    results.replaceChildren(...out);
    disposeCharts();
  });

  const page = head.concat(
    autoBox(),
    card("Find a fund", h("form", { class: "row", onsubmit: runSearch }, field("Search", text), h("button", { class: "primary", type: "submit" }, "Search")), found),
    card("Rank a category", h("form", { class: "stack", onsubmit: show }, h("div", { class: "row" }, field("Category", category), field("Compare over", span), field("Name contains (optional)", filter), h("label", { class: "check" }, unstated, "Include funds whose plan AMFI does not state")),
      h("div", { class: "row" }, Object.entries(WEIGHT_LABELS).map(([k, label]) => field(label + ", weight", weights[k]))), h("div", {}, h("button", { class: "primary", type: "submit" }, "Rank these funds"))),
      h("p", { class: "muted small" }, "Set a weight to 0 to ignore that measure. The starting weights are examples."), progress),
    results,
    h("div", { class: "muted small" }, info.total.toLocaleString("en-IN") + " funds, NAVs up to " + info.as_of));
  if (picks.search) runSearch();
  if (picks.category) show();
  api("/api/explore/status").then((s) => { if (s.running) setTimeout(() => waitForDownload(progress, show), 0); });
  return page;
}

async function schemeDetail(code) {
  const f = await api("/api/explore/fund/" + code);
  const updating = h("div", {}), planSpot = h("span", {});
  const top = [h("h1", {}, f.name), h("div", { class: "muted" }, [f.fund_house, f.category, "ISIN " + (f.isin || "—")].filter(Boolean).join(" · ")), planStatusChip(f),
    h("div", { class: "row" }, planSpot, growwButton({ kind: "mf" }), h("a", { class: "button", href: "#/find" }, "Back to find funds"), f.outdated ? h("button", { type: "button", onclick: attempt(async () => { await api("/api/explore/load", { method: "POST", json: { codes: [f.code] } }); await waitForDownload(updating, route); }) }, "Update returns") : null, f.tracked_id ? h("a", { class: "button", href: "#/fund/" + f.tracked_id }, "In your funds") : null)];
  top.push(updating);
  if (!f.series.length) {
    const progress = h("div", {});
    const load = attempt(async () => { await api("/api/explore/load", { method: "POST", json: { codes: [f.code] } }); await waitForDownload(progress, route); });
    // Fetch once by itself; the button is there to retry if that fails.
    if (!tried.has(f.code)) { tried.add(f.code); setTimeout(load, 0); }
    return top.concat(card("Getting return history", h("p", {}, "It downloads by itself."), h("div", {}, h("button", { type: "button", onclick: load }, "Try again")), progress));
  }
  const m = f.metrics["5"];
  top.push(h("div", { class: "grid" }, stat("Latest NAV", price(f.nav), f.nav_date), stat("1 year", pct(m.y1), "return"), stat("3 years", pct(m.y3), "a year"), stat("5 years", pct(m.y5), "a year")), ...outlookSection(f.code, planSpot));
  let peak = 0;
  const fall = f.series.map(([d, v]) => { peak = Math.max(peak, v); return [d, +((v / peak - 1) * 100).toFixed(2)]; });
  const zoom = { dataZoom: [{ type: "inside" }, { type: "slider" }], grid: { left: 8, right: 12, top: 30, bottom: 48, containLabel: true } };
  return top.concat(
    card("Compared over equal periods", table(["Period", "Return a year", "Typical 3Y", "Weakest 3Y", "Worst fall", "Swings"], Object.entries(f.metrics).map(([w, x]) => [w + " years", pct(x.window_return), pct(x.rolling_median), pct(x.rolling_worst), pct(x.worst_fall), pct(x.volatility)])),
      h("p", { class: "muted small" }, "A dash means the fund is younger than the period. History: " + m.history_years + " years."), m.jump ? h("div", { class: "alert" }, "This history has a one-day move over 25%. Check it before trusting these figures.") : null),
    card("NAV history", lineChart([{ name: "NAV", data: f.series, area: true }], "tall", zoom)),
    card("Fall from previous peak, %", lineChart([{ name: "Drawdown", data: fall, area: true }], "short", { color: ["#ffa47f"] })));
}

async function buildMix() {
  const list = await api("/api/explore/basket");
  const head = [h("h1", {}, "Try your own mix"), h("p", { class: "muted" }, "Optional. Put together any funds and amounts yourself, then see what that mix did in the past and what it could grow to at rates you assume. My plan does not need this. This is not advice.")];
  if (!list.length) return head.concat(card(null, empty("Nothing added yet."), h("div", {}, h("a", { class: "button primary", href: "#/explore" }, "Choose funds"))));
  const amounts = list.map((f) => ({ f, input: h("input", { type: "number", min: 0, step: 500, value: f.monthly, "aria-label": "Monthly amount for " + f.name }) }));
  const horizon = h("input", { type: "number", min: 1, max: 40, value: 10 }), lump = h("input", { type: "number", min: 0, step: 10000, value: 0 });
  const rates = [7, 10, 13].map((r) => h("input", { type: "number", step: 0.5, value: r, class: "tiny" }));
  const total = h("strong", {}), results = h("div", { class: "stack" }), progress = h("div", {});
  const items = () => amounts.map((a) => ({ code: a.f.code, monthly: +a.input.value || 0 }));
  const sum = () => { total.textContent = "Monthly total " + rupee(items().reduce((a, i) => a + i.monthly, 0)); };
  amounts.forEach((a) => a.input.addEventListener("input", sum)); sum();

  const run = attempt(async () => {
    await api("/api/explore/basket", { method: "PUT", json: { items: items() } });
    const d = await api("/api/explore/plan", { method: "POST", json: { items: items(), horizon: +horizon.value || 10, start: +lump.value || 0, low: +rates[0].value, mid: +rates[1].value, high: +rates[2].value } });
    const out = [];
    if (!d.monthly) { results.replaceChildren(card(null, empty("Enter a monthly amount for at least one fund."))); disposeCharts(); return; }
    out.push(card("Checks on this mix", d.checks.length ? d.checks.map((c) => h("div", { class: c.level === "warn" ? "alert" : "note" }, c.text)) : empty("None of the built-in checks were triggered. That does not make a plan suitable for you.")));
    if (d.missing.length) {
      const codes = items().map((i) => i.code), key = "plan|" + codes.join(","), first = !tried.has(key);
      const get = attempt(async () => {
        await waitForIdle(progress);
        if (!progress.isConnected) return;
        await api("/api/explore/load", { method: "POST", json: { codes } });
        await waitForDownload(progress, null);
        if (progress.isConnected) await run();
      });
      out.push(card(null, h("p", {}, (first ? "Getting return history for: " : "Return history is not yet available for: ") + d.missing.join(", ")),
        first ? null : h("div", {}, h("button", { type: "button", onclick: get }, "Try again"))));
      if (first) { tried.add(key); setTimeout(get, 0); }
    }
    if (d.past) {
      const p = d.past;
      out.push(card("If you had run this SIP from " + p.from + " to " + p.to,
        h("div", { class: "grid" }, stat("Put in", short(p.invested), p.months + " months"), stat("Worth", short(p.value), "gain " + short(p.value - p.invested), p.value < p.invested ? "bad" : "good"), stat("XIRR", pct(p.xirr), "a year, in the past"), stat("Worst fall of the mix", pct(d.mix_fall), d.mix_years ? "over " + d.mix_years + " shared years" : "")),
        lineChart([{ name: "Worth", data: p.path.map((x) => [x[0], Math.round(x[2])]), area: true }, { name: "Money put in", data: p.path.map((x) => [x[0], Math.round(x[1])]), dashed: true, extra: { color: "#eceeee" } }], "tall", { tooltip: { trigger: "axis", valueFormatter: (v) => rupee(v) }, yAxis: axis({ type: "value", axisLabel: { formatter: (v) => short(v) } }) }),
        h("p", { class: "muted small" }, "The period is the longest all chosen funds share, up to your horizon or 10 years. Funds picked because they did well will look good here; that is hindsight. Taxes and exit loads are not deducted.")));
    }
    const future = d.future;
    out.push(card("What it could grow to in " + future.years + " years",
      h("div", { class: "grid" }, future.cases.map((c) => stat("If it earns " + c.rate + "% a year", short(c.value), "Put in " + short(future.put_in) + " · " + short(c.real_value) + " in today's money"))),
      h("p", { class: "muted small" }, "These rates are your assumptions, the same whichever funds you pick. Past returns are not used here.")));
    out.push(h("div", { class: "wide" },
      card("Growth of 100 in each fund", d.growth.length ? lineChart(d.growth.map((g) => ({ name: g.name, data: g.data.map((x) => [x[0], +x[1].toFixed(1)]) })), "tall", { legend: { type: "scroll", textStyle: { color: "#9faca8" } } }) : empty("Needs return history.")),
      card("Where the monthly money goes", chart({ tooltip: { trigger: "item", valueFormatter: (v) => rupee(v) }, series: [{ type: "pie", radius: ["48%", "72%"], label: { color: "#eceeee" }, data: Object.entries(d.classes).map(([k, v]) => ({ name: CLASS_LABELS[k], value: v })) }] }, "tall"))));
    results.replaceChildren(...out);
    disposeCharts();
  });

  const remove = (code) => attempt(async () => { await api("/api/explore/basket", { method: "PUT", json: { items: items().filter((i) => i.code !== code) } }); route(); });
  const page = head.concat(
    card("Funds in this mix", table(["Fund", "Category", "Monthly ₹", ""], amounts.map((a) => [fundLink(a.f), shortCategory(a.f.category), a.input, h("button", { type: "button", onclick: remove(a.f.code) }, "Remove")])), total,
      h("form", { class: "row", onsubmit: run }, field("Years until you need it", horizon), field("Starting lump sum ₹ (future only)", lump), field("Weak %", rates[0]), field("Middle %", rates[1]), field("Strong %", rates[2]), h("button", { class: "primary", type: "submit" }, "Check this mix")),
      h("div", { class: "row" }, h("a", { class: "button", href: "#/explore" }, "Add more funds"), h("button", { type: "button", onclick: attempt(async () => {
        if (!confirm("Add these funds to My funds and save the amounts as planned SIPs? Nothing changes on Groww.")) return;
        const r = await api("/api/explore/track", { method: "POST", json: { items: items() } });
        toast(r.added + " added, " + r.updated + " already tracked. See SIP table.");
      }) }, "Save to my funds")), progress),
    results);
  run();
  return page;
}
