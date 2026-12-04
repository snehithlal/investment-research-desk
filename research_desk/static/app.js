"use strict";

async function dashboard() {
  const d = await api("/api/overview");
  const out = [h("h1", {}, "Market and portfolio"), autoBox()];
  out.push(h("div", { class: "grid" },
    d.indices.length ? d.indices.map((i) => h("div", { class: "card" },
      h("div", { class: "muted" }, i.name),
      h("div", { class: "row" }, h("div", { class: "big" }, Math.round(i.latest.close).toLocaleString("en-IN")), h("div", { class: i.latest.change_pct < 0 ? "bad" : "good" }, pct(i.latest.change_pct, 2))),
      lineChart([{ name: i.name, data: i.history }], "short", { legend: { show: false }, grid: { left: 0, right: 0, top: 6, bottom: 0 }, xAxis: { type: "time", show: false }, yAxis: { type: "value", scale: true, show: false } }),
      h("div", { class: "muted small" }, "P/E " + num(i.latest.pe, 1) + (i.pe_average ? ", average " + num(i.pe_average, 1) + " over " + i.pe_days + " days" : "") + " · " + i.latest.date)))
      : empty("No index data yet. It arrives with the first automatic update.")));
  out.push(h("div", { class: "grid" },
    stat("Current value", rupee(d.value.amount), "Funds: " + d.value.funds.basis + ". Stocks: " + d.value.stocks.basis),
    stat("Invested in funds", rupee(d.fund_invested.amount), d.fund_invested.basis),
    stat("Fund gain", rupee(d.fund_gain), d.fund_gain !== null && d.fund_invested.amount ? pct(d.fund_gain / d.fund_invested.amount * 100) + " on invested" : "", d.fund_gain < 0 ? "bad" : "good"),
    stat("XIRR", d.xirr.value !== null ? pct(d.xirr.value) : pct(d.noted_xirr, 2), d.xirr.value !== null ? "from order history, " + d.xirr.covered + " of " + d.xirr.total + " holdings" : "noted figure; import order history to calculate"),
    stat("Monthly SIPs", rupee(d.sip_total), d.sips.length + " funds")));
  out.push(h("div", { class: "wide" },
    card("Asset mix", d.mix.length ? chart({ tooltip: { trigger: "item" }, series: [{ type: "pie", radius: ["48%", "72%"], label: { color: "#eceeee" }, data: d.mix.map((m) => ({ name: m.label, value: Math.round(m.value) })) }] }) : empty("Needs fund units or a Groww holdings import."),
      d.mix_missing ? h("div", { class: "note" }, d.mix_missing + " holdings have no individual value yet. Enter units or value on each fund, or import your Groww holdings, to see the full split.") : null),
    card("Monthly SIPs by fund", d.sips.length ? chart({ tooltip: { trigger: "item" }, xAxis: axis({ type: "value" }), yAxis: { type: "category", data: d.sips.map((s) => s.name).reverse() }, series: [{ type: "bar", data: d.sips.map((s) => s.monthly_amount).reverse() }], grid: { left: 8, right: 32, top: 16, bottom: 8, containLabel: true } }) : empty("No active SIPs."))));
  out.push(h("div", { class: "wide" },
    card("Direct stock sectors", d.sectors.length ? chart({ tooltip: { trigger: "item", valueFormatter: (v) => pct(v) }, xAxis: axis({ type: "value", max: 100 }), yAxis: { type: "category", data: d.sectors.map((s) => s.name) }, series: [{ type: "bar", data: d.sectors.map((s) => +s.pct.toFixed(1)), markLine: { symbol: "none", data: [{ xAxis: d.limits.sector_pct }], lineStyle: { color: "#eceeee" } } }] }) : empty("Needs stock prices. They arrive with the automatic update.")),
    card("Market breadth: NSE stocks above 200-DMA", d.breadth.length ? lineChart([{ name: "% above", data: d.breadth.map((b) => [b.date, +b.above_200dma_pct.toFixed(1)]), area: true }]) : empty("Needs 200 days of prices."))));
  out.push(h("div", { class: "wide" },
    card("Needs your attention", d.alerts.length ? d.alerts.map((a) => h("div", { class: "alert" }, h("strong", {}, a.type + ": "), a.text)) : empty("Nothing flagged.")),
    card("Watchlist inside your buy zone", d.buy_zone.length ? table(["Stock", "Price", "Buy up to", "Conviction"], d.buy_zone.map((b) => [b.name, price(b.price), price(b.buy_up_to), b.conviction ? b.conviction + " of 5" : "—"])) : empty("Set a buy-up-to price on a stock's thesis."))));
  return out;
}

function fundReturn(fund, years) {
  const synced = fund.returns[years];
  if (synced !== null) return pct(synced, 2);
  const ref = fund.reference && fund.reference["y" + years];
  return ref === null || ref === undefined ? "—" : pct(ref, 2) + " *";
}

async function funds() {
  const list = await api("/api/funds");
  const rows = list.map((f) => {
    const ref = f.reference || {};
    return [h("div", {}, h("a", { href: "#/fund/" + f.id }, f.name), h("div", { class: "muted small" }, f.category || "")),
      f.sip ? rupee(f.sip) : "—",
      h("div", {}, f.nav ? price(f.nav[1]) : price(ref.nav) + " *", h("div", { class: "muted small" }, f.nav ? f.nav[0] : ref.nav_date || "")),
      fundReturn(f, "1"), fundReturn(f, "3"), fundReturn(f, "5"), pct(ref.expense, 2),
      ref.aum_cr ? ref.aum_cr.toLocaleString("en-IN") : "—", ref.exit_load || "—", growwButton(f)];
  });
  return [h("h1", {}, "My funds"),
    h("div", { class: "note" }, "Values marked * were copied from public fund pages (the date is on each fund page) and sites disagree on some. After a sync, NAV and returns are calculated from NAV history instead. Expense ratio, size and exit load always come from that copy."),
    card(null, list.length ? table(["Fund", "SIP", "NAV", "1Y", "3Y a year", "5Y a year", "Expense", "Size ₹ Cr", "Exit load", ""], rows) : empty("No funds. Run ./run.sh seed.")),
    addForm("mf")];
}

function addForm(kind) {
  const name = h("input", { required: true }), key = h("input", { required: true }), sector = h("input", {});
  const klass = h("select", {}, [["equity_fund", "Equity fund"], ["debt_fund", "Debt fund"], ["metal_fund", "Gold or silver"]].map((o) => h("option", { value: o[0] }, o[1])));
  const lender = h("select", {}, h("option", { value: "0" }, "No"), h("option", { value: "1" }, "Yes"));
  const form = h("form", { class: "row", onsubmit: attempt(async () => {
    const body = { kind, name: name.value.trim() };
    if (kind === "mf") Object.assign(body, { isin: key.value.trim().toUpperCase(), asset_class: klass.value });
    else Object.assign(body, { symbol: key.value.trim().toUpperCase(), sector: sector.value.trim() || null, is_financial: lender.value === "1" });
    await api("/api/instruments", { method: "POST", json: body });
    toast("Added. Its data downloads by itself."); route();
  }) }, field("Name", name), field(kind === "mf" ? "ISIN (Direct Growth)" : "NSE symbol", key),
    kind === "mf" ? field("Class", klass) : [field("Sector", sector), field("Bank or lender?", lender)],
    h("button", { class: "primary", type: "submit" }, "Add"));
  return card(kind === "mf" ? "Track another fund" : "Add a stock to your watchlist", form);
}

function holdingForm(item) {
  const held = item.holding || {};
  const box = (v) => h("input", { type: "number", step: "any", min: "0", value: v === null || v === undefined ? "" : v });
  const units = box(held.units), value = box(held.noted_value), invested = box(held.invested);
  return card("Your holding", h("p", { class: "muted small" }, "Enter units (the value then follows each sync), or just the current value shown in Groww."),
    h("form", { class: "row", onsubmit: attempt(async () => {
      await api("/api/holdings/" + item.id, { method: "PUT", json: { units: units.value ? +units.value : null, value: value.value ? +value.value : null, invested: invested.value ? +invested.value : null } });
      toast("Holding saved");
    }) }, field("Units", units), field("or current value ₹", value), field("Amount invested ₹", invested), h("button", { class: "primary", type: "submit" }, "Save"),
      item.holding ? h("button", { type: "button", onclick: attempt(async () => { if (!confirm("Remove this holding? The fund or stock stays tracked.")) return; await api("/api/holdings/" + item.id, { method: "DELETE" }); route(); }) }, "Remove holding") : null));
}

function symbolForm(stock) {
  const symbol = h("input", { required: true, value: stock.symbol || "" });
  return card("NSE symbol", h("p", { class: "muted small" }, "Prices are matched by this symbol."),
    h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/instruments/" + stock.id + "/symbol", { method: "PUT", json: { symbol: symbol.value.trim() } }); toast("Symbol saved. Past prices appear if already synced."); route(); }) },
      field("Symbol", symbol), h("button", { type: "submit" }, "Save symbol")));
}

function linkForm(item) {
  const url = h("input", { type: "url", placeholder: "https://groww.in/...", class: "long", value: item.groww_url || "" });
  return card("Groww link", h("p", { class: "muted small" }, "Paste the address of this exact page on Groww, after checking it is the right one."),
    h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/instruments/" + item.id + "/groww", { method: "PUT", json: { url: url.value.trim() } }); toast("Link saved"); route(); }) },
      field("Address", url), h("button", { type: "submit" }, "Save link"), growwButton(item)));
}

async function fundDetail(id) {
  const f = await api("/api/funds/" + id);
  let peak = 0;
  const fall = f.series.map(([d, v]) => { peak = Math.max(peak, v); return [d, +((v / peak - 1) * 100).toFixed(2)]; });
  const roll = (y) => (f.rolling[y] ? pct(f.rolling[y].median) : "—");
  const range = (y) => (f.rolling[y] ? "from " + pct(f.rolling[y].min) + " to " + pct(f.rolling[y].max) : "needs more history");
  return [h("h1", {}, f.name), h("div", { class: "muted" }, (f.category || "") + " · ISIN " + (f.isin || "—")),
    h("div", { class: "grid" }, stat("Latest NAV", f.nav ? price(f.nav[1]) : "—", f.nav ? f.nav[0] : "arrives with the next update"),
      stat("3-year rolling, median", roll("3"), range("3")), stat("5-year rolling, median", roll("5"), range("5")), stat("Worst fall", pct(f.max_drawdown), "peak to trough")),
    card("NAV history", f.series.length > 1 ? lineChart([{ name: "NAV", data: f.series, area: true }], "tall", { dataZoom: [{ type: "inside" }, { type: "slider" }], grid: { left: 8, right: 12, top: 30, bottom: 48, containLabel: true } }) : empty("No history yet. It arrives with the next update.")),
    card("Fall from previous peak, %", f.series.length > 1 ? lineChart([{ name: "Drawdown", data: fall, area: true }], "short", { color: ["#ffa47f"] }) : empty("No history yet.")),
    f.scheme_code ? h("div", {}, h("a", { class: "button primary", href: "#/scheme/" + f.scheme_code }, "Expected range and detailed graphs")) : null,
    f.reference ? card("Reference figures, copied " + (f.reference.collected_on || "from public pages"), table(["Expense", "Size ₹ Cr", "Exit load", "NAV then"], [[pct(f.reference.expense, 2), f.reference.aum_cr.toLocaleString("en-IN"), f.reference.exit_load, price(f.reference.nav) + " on " + f.reference.nav_date]]),
      f.reference.note ? h("div", { class: "note" }, f.reference.note) : null,
      h("div", { class: "small" }, f.reference.sources.map((s) => h("div", {}, h("a", { href: s, target: "_blank", rel: "noopener" }, s))))) : null,
    holdingForm(f), linkForm(f)];
}

const showValue = (v) => (v === null || v === undefined ? "no data" : num(v));
const checkChips = (result) => (result.status === "separate" ? [h("span", { class: "chip unknown" }, "Screened separately")] : result.checks.map((c) => h("span", { class: "chip " + (c.passed === null ? "unknown" : c.passed ? "" : "fail"), title: showValue(c.value) }, c.label + ": " + showValue(c.value))));

async function stocks() {
  const list = await api("/api/stocks");
  const rows = list.map((s) => {
    const m = s.metrics;
    return [h("div", {}, h("a", { href: "#/stock/" + s.id }, s.name), h("div", { class: "muted small" }, (s.symbol || "no NSE symbol yet") + (s.sector ? " · " + s.sector : "")), s.badges.map((b) => h("span", { class: "chip" }, b))),
      price(m.close), pct(m.roce), num(m.debt_equity), pct(m.profit_cagr_3y), pct(m.vs_dma_pct), num(m.rsi_weekly, 0),
      h("div", {}, s.result.status, h("div", {}, checkChips(s.result))), growwButton(s)];
  });
  const file = h("input", { type: "file", accept: ".csv", required: true });
  const points = list.filter((s) => s.metrics.roce !== null && s.metrics.pe_discount_pct !== null).map((s) => ({ name: s.name, value: [+s.metrics.pe_discount_pct.toFixed(1), +s.metrics.roce.toFixed(1)] }));
  return [h("h1", {}, "Stocks and screener"), h("p", { class: "muted" }, "Matches against your rules (change them under Data and backup). Missing data never passes. These are not recommendations."),
    card(null, list.length ? table(["Stock", "Close", "ROCE", "Debt/equity", "Profit CAGR 3Y", "vs 200-DMA", "Weekly RSI", "Your rules", ""], rows) : empty("Add a stock below.")),
    card("Quality against valuation", points.length ? chart({ tooltip: { trigger: "item", formatter: (p) => p.data.name }, xAxis: axis({ type: "value", name: "Discount to median P/E %", nameLocation: "middle", nameGap: 28 }), yAxis: axis({ type: "value", name: "ROCE %" }), grid: { left: 12, right: 24, top: 36, bottom: 36, containLabel: true }, series: [{ type: "scatter", symbolSize: 14, data: points, label: { show: true, formatter: (p) => p.data.name, position: "right", color: "#eceeee" } }] }) : empty("Needs fundamentals with 3 or more years of filed EPS.")),
    addForm("stock"),
    card("Import fundamentals", h("p", { class: "muted small" }, "Fill data/templates/fundamentals.csv from company filings (one row per stock per year), then upload it."),
      h("form", { class: "row", onsubmit: attempt(async () => { const form = new FormData(); form.append("file", file.files[0]); const r = await api("/api/fundamentals", { method: "POST", form }); toast("Imported " + r.added + " rows. " + r.errors.slice(0, 3).join("; ")); route(); }) }, field("CSV file", file), h("button", { class: "primary", type: "submit" }, "Import")))];
}

async function stockDetail(id) {
  const s = await api("/api/stocks/" + id), m = s.metrics, t = s.thesis || {};
  const priceSeries = [{ name: "Close", data: s.prices, area: true }, { name: "200-DMA", data: s.dma, dashed: true, extra: { color: "#f5b84b" } }];
  if (t.buy_up_to) priceSeries[0].extra = { markLine: { symbol: "none", data: [{ yAxis: t.buy_up_to, name: "Buy up to" }], label: { formatter: "Buy up to", color: "#eceeee" } } };
  const years = s.annual.map((a) => "FY" + a.fiscal_year);
  const bars = (series, type) => chart({ xAxis: { type: "category", data: years }, yAxis: axis({ type: "value" }), series: series.map((x) => ({ name: x[0], type: type || "bar", data: s.annual.map((a) => (a[x[1]] === null ? null : +(+a[x[1]]).toFixed(2))) })) }, "short");
  const status = h("select", {}, ["Watchlist", "Core Holding", "Exit Watch", "Archived"].map((o) => h("option", { value: o, selected: t.status === o }, o)));
  const conviction = h("input", { type: "number", min: 1, max: 5, value: t.conviction || "" }), horizon = h("input", { type: "number", min: 1, max: 40, value: t.horizon_years || "" });
  const buy = h("input", { type: "number", step: "any", min: 0, value: t.buy_up_to || "" });
  const bull = h("textarea", { "aria-label": "Bull case", value: t.bull_case || "" }), bear = h("textarea", { "aria-label": "Bear case", value: t.bear_case || "" });
  const metric = h("select", {}, ["roce", "roe", "debt_equity", "profit_cagr_3y", "sales_cagr_3y", "pledge_pct", "promoter_pct", "close", "rsi_weekly", "vs_dma_pct"].map((o) => h("option", { value: o }, o)));
  const op = h("select", {}, h("option", { value: "<" }, "below"), h("option", { value: ">" }, "above")), level = h("input", { type: "number", step: "any", required: true });
  const exDate = h("input", { type: "date", required: true }), factor = h("input", { type: "number", step: "any", min: 0.01, required: true });
  const doc = h("textarea", { "aria-label": "Results or transcript text", placeholder: "Paste results, annual report section or call transcript" });
  const section = { revenue_drivers: "Revenue drivers", margin_drivers: "Margin drivers", capex_plans: "Capex plans", guidance: "Guidance", red_flags: "Red flags" };
  const summaries = s.summaries.map((x) => h("div", { class: "card" }, h("div", { class: "muted small" }, x.created_at + " · " + x.model), Object.entries(section).map(([key, label]) => h("div", {}, h("strong", {}, label), (x.result[key] || []).length ? h("ul", {}, x.result[key].map((i) => h("li", {}, i.point, " ", h("span", { class: "chip " + (i.verified ? "" : "fail"), title: i.quote }, i.verified ? "quote found" : "quote not found, check")))) : h("div", { class: "muted small" }, "Nothing stated")))));

  return [h("div", { class: "row" }, h("h1", {}, s.name + " " + price(m.close)), growwButton(s)),
    h("div", { class: "muted" }, (s.symbol || "no NSE symbol yet") + " · " + (s.sector || "no sector") + (m.date ? " · close of " + m.date : "")),
    h("div", {}, checkChips(s.result)), s.result.note ? h("div", { class: "note" }, s.result.note) : null,
    card("Price and 200-day average", s.prices.length ? lineChart(priceSeries, "tall", { dataZoom: [{ type: "inside" }] }) : empty("No prices yet. They arrive with the next update.")),
    h("div", { class: "wide" },
      card("Weekly RSI (14)", s.rsi.length ? lineChart([{ name: "RSI", data: s.rsi, extra: { color: "#b9a3ff", markLine: { symbol: "none", data: [{ yAxis: 30 }, { yAxis: 70 }] } } }], "short") : empty("Needs about 100 weeks of prices.")),
      card("Delivery share, last 20 days", s.delivery.length ? chart({ xAxis: { type: "category", data: s.delivery.map((d) => d.date.slice(5)) }, yAxis: axis({ type: "value" }), series: [{ name: "Delivery %", type: "bar", data: s.delivery.map((d) => d.delivery_pct) }] }, "short") : empty("No data.")),
      card("Sales and profit", years.length ? bars([["Sales", "sales"], ["Profit", "profit"]]) : empty("Import fundamentals.")),
      card("ROCE and ROE, %", years.length ? bars([["ROCE", "roce"], ["ROE", "roe"]], "line") : empty("Import fundamentals.")),
      card("P/E against 5-year median", s.pe_points.length ? [lineChart([{ name: "P/E", data: s.pe_points }], "short"), h("div", { class: "muted small" }, "Now " + num(m.pe, 1) + ", median " + (m.pe_median_5y ? num(m.pe_median_5y, 1) : "needs 36 months"))] : empty("Needs filed EPS and prices.")),
      card("Promoter holding and pledge, %", years.length ? bars([["Promoter", "promoter_pct"], ["Pledge", "pledge_pct"]], "line") : empty("Import fundamentals."))),
    card("Thesis", h("form", { class: "card", onsubmit: attempt(async () => {
      await api("/api/thesis/" + id, { method: "PUT", json: { status: status.value, conviction: conviction.value ? +conviction.value : null, horizon_years: horizon.value ? +horizon.value : null, buy_up_to: buy.value ? +buy.value : null, bull_case: bull.value, bear_case: bear.value } });
      toast("Thesis saved"); route();
    }) }, h("div", { class: "row" }, field("Status", status), field("Conviction 1-5", conviction), field("Horizon, years", horizon), field("Buy up to ₹", buy)), field("Bull case", bull), field("Bear case", bear), h("div", {}, h("button", { class: "primary", type: "submit" }, "Save thesis"))),
      s.revisions.length ? h("div", { class: "muted small" }, "Saved " + s.revisions.length + " recent versions, latest " + s.revisions[0].saved_at) : null),
    card("Exit triggers", s.triggers.map((r) => h("div", { class: "row" }, r.metric + " " + (r.op === "<" ? "below " : "above ") + r.threshold, h("button", { onclick: attempt(async () => { await api("/api/triggers/" + r.id, { method: "DELETE" }); route(); }) }, "Remove"))),
      h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/triggers/" + id, { method: "POST", json: { metric: metric.value, op: op.value, threshold: +level.value } }); route(); }) }, field("Measure", metric), field("When", op), field("Level", level), h("button", { type: "submit" }, "Add trigger"))),
    card("Summarise results or a call", h("p", { class: "muted small" }, "Only the text you paste is sent to the model you configured in .env. Do not paste anything private."), doc,
      h("div", {}, h("button", { class: "primary", onclick: attempt(async (e) => { e.target.disabled = true; try { await api("/api/summaries/" + id, { method: "POST", json: { text: doc.value } }); route(); } finally { e.target.disabled = false; } }) }, "Summarise")), summaries),
    holdingForm(s),
    card("Splits and bonuses", h("p", { class: "muted small" }, "Factor is new shares per old share: a 1-to-5 split is 5, a 1:1 bonus is 2."), s.actions.map((a) => h("div", {}, a.ex_date + " · factor " + a.factor)),
      h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/actions/" + id, { method: "POST", json: { ex_date: exDate.value, factor: +factor.value } }); route(); }) }, field("Ex-date", exDate), field("Factor", factor), h("button", { type: "submit" }, "Add"))),
    symbolForm(s), linkForm(s)];
}

async function invest() {
  const amount = h("input", { type: "number", min: 0, step: 1000, value: 50000 });
  const result = h("div", { class: "card" });
  const load = attempt(async () => {
    const d = await api("/api/allocate?amount=" + (+amount.value || 0));
    result.replaceChildren(h("h2", {}, d.incomplete ? "Split by your target mix" : "Filling the gaps to your target mix"),
      d.incomplete ? h("div", { class: "note" }, "Not every holding has a current value yet, so this is a plain split by your target mix. Open each fund and enter units or value, or import your Groww holdings, to fill the gaps instead.") : "",
      table(["Asset class", "Held now", "Your target", "From this amount"], d.rows.map((r) => [r.label, rupee(r.current), pct(r.target, 0), rupee(r.add)])),
      chart({ xAxis: { type: "category", data: d.rows.map((r) => r.label) }, yAxis: axis({ type: "value" }), series: (d.incomplete ? [] : [{ name: "Held now", type: "bar", stack: "a", data: d.rows.map((r) => Math.round(r.current)) }]).concat([{ name: "Added", type: "bar", stack: "a", color: "#6aa8ff", data: d.rows.map((r) => Math.round(r.add)) }]) }));
  });
  load();
  const [list, fundList] = await Promise.all([api("/api/stocks"), api("/api/funds")]);
  const passing = list.filter((s) => s.result.status === "pass");
  const sipInputs = fundList.map((f) => ({ f, input: h("input", { type: "number", min: 0, step: 500, value: f.planned === null ? f.sip : f.planned, "aria-label": "New SIP for " + f.name }), change: h("span", {}), action: h("span", {}) }));
  const total = h("strong", {});
  const refresh = () => {
    let sum = 0;
    for (const x of sipInputs) {
      const next = +x.input.value || 0, diff = next - x.f.sip; sum += next;
      x.change.textContent = (diff > 0 ? "+" : "") + rupee(diff);
      x.action.textContent = diff === 0 ? (next ? "Keep" : "No SIP") : !x.f.sip ? "Start" : !next ? "Stop" : diff > 0 ? "Increase" : "Reduce";
    }
    total.textContent = "New monthly total " + rupee(sum) + " (now " + rupee(fundList.reduce((a, f) => a + f.sip, 0)) + ")";
  };
  sipInputs.forEach((x) => x.input.addEventListener("input", refresh)); refresh();
  return [h("h1", {}, "SIP table and stocks"), h("p", { class: "muted" }, "Arithmetic on your own targets and rules, for the funds you already track. It never suggests selling."),
    h("div", { class: "note" }, "For a plan that picks funds by itself, open ", h("a", { href: "#/" }, "My plan"), "."),
    card(null, h("form", { class: "row", onsubmit: load }, field("Amount to invest ₹", amount), h("button", { class: "primary", type: "submit" }, "Split it"))), result,
    card("Plan your SIPs", table(["Fund", "Current SIP", "New SIP", "Change", "Action"], sipInputs.map((x) => [x.f.name, rupee(x.f.sip), x.input, x.change, x.action])), total,
      h("div", {}, h("button", { class: "primary", onclick: attempt(async () => { await api("/api/sips", { method: "PUT", json: { planned: Object.fromEntries(sipInputs.map((x) => [x.f.id, +x.input.value || 0])) } }); toast("Plan saved. It does not change anything on Groww."); }) }, "Save plan"))),
    card("Stocks passing your rules", passing.length ? table(["Stock", "Close", "ROCE", "vs 200-DMA", ""], passing.map((s) => [h("a", { href: "#/stock/" + s.id }, s.name), price(s.metrics.close), pct(s.metrics.roce), pct(s.metrics.vs_dma_pct), growwButton(s)])) : empty("No tracked stock passes all rules, or fundamentals are missing."))];
}

async function planner() {
  const [o, fundList] = await Promise.all([api("/api/overview"), api("/api/funds")]);
  const amountOf = (f) => (f.planned === null ? f.sip : f.planned);
  const planTotal = fundList.reduce((a, f) => a + amountOf(f), 0);
  const inPlan = fundList.filter((f) => amountOf(f) > 0);
  const hasPlan = fundList.some((f) => f.planned !== null);
  const start = h("input", { type: "number", min: 0, step: 10000, value: Math.round(o.value.amount || 0) });
  const monthly = h("input", { type: "number", min: 0, step: 1000, value: planTotal || o.sip_total || 30000 });
  const years = h("input", { type: "number", min: 1, max: 40, value: 10 });
  const rates = [7, 10, 13].map((r) => h("input", { type: "number", step: 0.5, value: r }));
  const out = h("div", { class: "card" }), byFund = h("div", { class: "card" });
  const load = attempt(async () => {
    const q = new URLSearchParams({ start: start.value || 0, monthly: monthly.value || 0, years: years.value || 10, low: rates[0].value, mid: rates[1].value, high: rates[2].value });
    const d = await api("/api/planner?" + q);
    const x = d.put_in_path.map((_, i) => "Year " + i);
    out.replaceChildren(
      h("div", { class: "grid" }, d.cases.map((c) => stat(c.rate + "% a year", short(c.value), "Put in " + short(d.put_in) + " · gain " + short(c.gain) + " · " + short(c.real_value) + " in today's money"))),
      chart({ tooltip: { trigger: "axis", valueFormatter: (v) => short(v) }, xAxis: { type: "category", data: x }, yAxis: axis({ type: "value", axisLabel: { formatter: (v) => short(v) } }),
        series: d.cases.map((c) => ({ name: c.rate + "%", type: "line", showSymbol: false, data: c.path.map(Math.round) })).concat([{ name: "Money put in", type: "line", showSymbol: false, lineStyle: { type: "dashed", color: "#eceeee" }, itemStyle: { color: "#eceeee" }, data: d.put_in_path.map(Math.round) }]) }, "tall"),
      h("div", { class: "alert" }, "If markets fall " + d.shock_pct + "% just before you need the money, the middle case drops to " + short(d.cases[1].after_shock) + " against " + short(d.put_in) + " put in."));
    const share = (f) => (planTotal ? (amountOf(f) / planTotal) * (+monthly.value || 0) : 0);
    byFund.replaceChildren(h("h2", {}, "Fund by fund: new monthly money only"),
      h("p", { class: "muted small" }, "Your monthly amount is divided in the proportions of " + (hasPlan ? "your saved SIP plan" : "your current SIPs") + " (edit them under SIP table). Every fund uses the same assumed rate, so this shows where the money goes, not which fund will do better. The starting amount is not included."),
      inPlan.length ? table(["Fund", "Monthly", "Put in"].concat(d.cases.map((c) => "At " + c.rate + "%"), ["Past 3Y", "Past 5Y", "Expense", "Exit load", ""]),
        inPlan.map((f) => {
          const m = share(f), ref = f.reference || {};
          return [h("div", {}, h("a", { href: "#/fund/" + f.id }, f.name), h("div", { class: "muted small" }, f.category || "")), rupee(m), short(m * 12 * d.years)]
            .concat(d.cases.map((c) => short(m * c.per_monthly_rupee)), [fundReturn(f, "3"), fundReturn(f, "5"), pct(ref.expense, 2), ref.exit_load || "—", growwButton(f)]);
        })) : empty("No SIPs or saved plan yet."),
      h("p", { class: "muted small" }, "Past returns are per year. * means copied from a public fund page, not yet calculated from synced NAVs. Past returns do not predict future ones."));
  });
  load();
  const preset = (label, value) => h("button", { type: "button", onclick: () => { monthly.value = value; load(); } }, label);
  return [h("h1", {}, "What it could grow to"), h("p", { class: "muted" }, "Return rates are assumptions, not forecasts. Taxes, exit loads and brokerage are not deducted. Today's money uses your inflation setting."),
    card(null, h("div", { class: "row" }, preset("Current SIPs " + rupee(o.sip_total), o.sip_total), hasPlan && planTotal ? preset("Saved plan " + rupee(planTotal), planTotal) : null, preset("₹60,000", 60000), preset("₹80,000", 80000)),
      h("form", { class: "row", onsubmit: load }, field("Starting amount ₹", start), field("Monthly ₹", monthly), field("Years", years), field("Weak %", rates[0]), field("Middle %", rates[1]), field("Strong %", rates[2]), h("button", { class: "primary", type: "submit" }, "Calculate"))),
    out, byFund];
}

async function importer() {
  const file = h("input", { type: "file", accept: ".csv,.xlsx", required: true });
  const kind = h("select", {}, h("option", { value: "holdings" }, "Holdings"), h("option", { value: "orders" }, "Order history"));
  const what = h("select", {}, h("option", { value: "stock" }, "Stocks"), h("option", { value: "mf" }, "Mutual funds"));
  const out = h("div", {});
  const send = async (commit) => {
    if (!file.files[0]) throw new Error("Choose a file first");
    const form = new FormData(); form.append("file", file.files[0]); form.append("kind", kind.value); form.append("instrument_kind", what.value); form.append("commit", commit);
    return api("/api/import", { method: "POST", form });
  };
  const preview = attempt(async () => {
    const r = await send(false);
    out.replaceChildren(card("Preview: " + r.total + " rows read, " + r.skipped.length + " skipped",
      table(["Line", "Name", "ISIN or symbol", "Units", "Amount"], r.rows.map((x) => [x.line, x.name, x.isin || x.symbol || "—", x.units, rupee(x.invested !== undefined ? x.invested : x.amount)])),
      r.skipped.length ? h("div", { class: "note" }, r.skipped.slice(0, 10).map((s) => h("div", {}, "Line " + s.line + ": " + s.reason))) : "",
      h("div", {}, h("button", { class: "primary", onclick: attempt(async () => { const done = await send(true); out.replaceChildren(card("Imported", h("p", {}, done.added + " added, " + done.duplicates + " already present."), done.unmatched.length ? h("div", { class: "alert" }, "Not matched, add these first: " + done.unmatched.join(", ")) : "", done.needs_symbol.length ? h("div", { class: "note" }, "Add the NSE symbol on each of these stock pages so prices load: " + done.needs_symbol.join(", ")) : "")); }) }, "Import these rows"))));
  });
  return [h("h1", {}, "Import from Groww"), h("p", { class: "muted" }, "Drop in a holdings or order history export (CSV or XLSX). You see a preview first, and a local database copy is made before writing. Column names have not yet been checked against a real Groww export."),
    card(null, h("form", { class: "row", onsubmit: preview }, field("File", file), field("Report", kind), field("Contains", what), h("button", { class: "primary", type: "submit" }, "Preview"))), out];
}

async function data() {
  const [health, settings] = await Promise.all([api("/api/health"), api("/api/settings")]);
  const phrase = h("input", { type: "password", minlength: 8, autocomplete: "off" });
  const file = h("input", { type: "file", accept: ".json" });
  const inputs = {};
  const group = (title, key, labels) => h("div", {}, h("strong", {}, title), h("div", { class: "row" }, Object.entries(labels).map(([k, label]) => { inputs[key + "." + k] = h("input", { type: "number", step: "any", value: settings[key][k] }); return field(label, inputs[key + "." + k]); })));
  const near = h("input", { type: "number", value: settings.near_dma_pct }), inflation = h("input", { type: "number", value: settings.inflation_pct });
  const cloud = (path, confirmText) => attempt(async () => { if (confirmText && !confirm(confirmText)) return; const r = await api(path, { method: "POST", json: { passphrase: phrase.value } }); toast(r.message); });
  return [h("h1", {}, "Data and backup"),
    h("div", { class: "grid" }, stat("Latest stock prices", health.latest_price || "none"), stat("Latest fund NAV", health.latest_nav || "none"), stat("Price rows", health.counts.price_eod.toLocaleString("en-IN")), stat("Last cloud backup", health.last_cloud_backup ? health.last_cloud_backup.slice(0, 10) : "never")),
    autoBox(),
    card("Updates", h("p", { class: "muted small" }, "Data updates by itself every few hours while the app is running. Sync now is only for when you do not want to wait. The first update downloads a few years of history and can take an hour or more."),
      h("div", {}, h("button", { class: "primary", onclick: attempt(async () => { await api("/api/sync", { method: "POST" }); toast("Sync started"); }) }, "Sync now"), " ", h("button", { onclick: () => route() }, "Refresh")),
      health.runs.length ? table(["Job", "Finished", "Status", "Detail"], health.runs.map((r) => [r.job, (r.finished_at || "").slice(0, 16).replace("T", " "), h("span", { class: r.status === "ok" ? "good" : "bad" }, r.status), r.message || ""])) : empty("No sync has run yet.")),
    card("Backup", h("div", { class: "muted small" }, "Database: " + health.database),
      h("div", { class: "row" }, h("a", { class: "button", href: "/api/backup/export" }, "Export to file")),
      h("div", { class: "row" }, field("Restore from a file", file), h("button", { onclick: attempt(async () => { if (!file.files[0]) throw new Error("Choose a file"); if (!confirm("Replace your records with this backup? A local copy is saved first.")) return; const form = new FormData(); form.append("file", file.files[0]); toast((await api("/api/backup/restore", { method: "POST", form })).message); }) }, "Restore")),
      h("div", { class: "row" }, field("Cloud backup passphrase (not stored)", phrase), h("button", { class: "primary", onclick: cloud("/api/backup/cloud") }, "Back up to cloud"), h("button", { onclick: cloud("/api/backup/cloud/restore", "Replace your records with the latest cloud backup? A local copy is saved first.") }, "Restore from cloud"))),
    card("Your rules and targets", h("p", { class: "muted small" }, "The starting numbers are examples. Set your own."),
      h("form", { class: "card", onsubmit: attempt(async () => {
        const body = { target_mix: {}, limits: {}, screen_rules: {}, near_dma_pct: +near.value, inflation_pct: +inflation.value };
        for (const [path, input] of Object.entries(inputs)) { const [a, b] = path.split("."); body[a][b] = +input.value; }
        await api("/api/settings", { method: "PUT", json: body }); toast("Saved");
      }) },
        group("Target mix, % (must add to 100)", "target_mix", { equity_fund: "Equity funds", stock: "Direct stocks", debt_fund: "Debt funds", metal_fund: "Gold and silver" }),
        group("Concentration limits, %", "limits", { stock_pct: "One stock", sector_pct: "One sector" }),
        group("Screen rules", "screen_rules", { min_roce: "ROCE above", max_debt_equity: "Debt/equity below", min_profit_cagr_3y: "3Y profit CAGR above", max_pledge_pct: "Pledge below" }),
        h("div", { class: "row" }, field("Near 200-DMA, ±%", near), field("Inflation, %", inflation), h("button", { class: "primary", type: "submit" }, "Save rules"))))];
}

const routes = { "": guidePage, plan: guidePage, find: findPage, dashboard, explore: explorer, scheme: schemeDetail, mix: buildMix, funds, fund: fundDetail, stocks, stock: stockDetail, invest, planner, import: importer, data };
let turn = 0;
async function route(moved) {
  const mine = ++turn;
  const [name, id] = location.hash.replace(/^#\//, "").split("/");
  const section = { fund: "funds", stock: "stocks", scheme: "find", plan: "" }[name] ?? (name || "");
  document.querySelectorAll("nav a").forEach((a) => a.setAttribute("aria-current", a.getAttribute("href") === "#/" + section ? "page" : "false"));
  const more = document.getElementById("more");
  more.open = !!more.querySelector("a[aria-current=page]"); // closed unless you are on one of its screens
  const view = document.getElementById("view");
  const done = busy(view); // the old screen dims if the next one is slow
  try {
    const content = await (routes[name || ""] || guidePage)(Number(id) || id);
    if (mine !== turn) return;
    view.replaceChildren(...content.filter(Boolean));
    disposeCharts();
    if (moved) { window.scrollTo(0, 0); enter(view); }
  } catch (error) {
    if (mine === turn) view.replaceChildren(h("div", { class: "alert" }, error.message));
  } finally { done(mine !== turn); }
}
addEventListener("hashchange", () => route(true));
route(true);
// Fetch the other main screen ahead of time.
setTimeout(() => api("/api/guide/leaders?types=").then((d) => remembered.leaders.set("", d)).catch(() => {}), 1500);
