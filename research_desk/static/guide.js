"use strict";
// "Where to invest": scans the funds by itself and shows the result of your rules. Also the detailed view of one fund.

const guideState = { monthly: null, years: 10, keep: true };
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
  const out = [h("div", { class: "grid" }, outcome.cases.map((c) => stat(c.label, money(c.value), pct(c.rate) + " a year · put in " + money(outcome.put_in), c.value < outcome.put_in ? "bad" : c.key === "typical" ? "good" : "")))];
  if (found.typical > 15) out.push(h("div", { class: "alert" }, "The middle past rate of " + pct(found.typical) + " a year is high and unlikely to carry on for " + years + " years. Plan on the poor case or the cautious line."));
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

function slotRows(d) {
  return d.slots.map((s) => {
    const part = h("div", {}, h("strong", {}, s.label), h("div", { class: "muted small" }, pct(s.percent, 0) + " of the money"));
    if (!s.pick) {
      const why = s.pending ? "Waiting for returns of " + s.pending + " of " + s.total + " funds" : "Not enough funds with " + d.window + " years of history";
      return [part, h("span", { class: "muted" }, why), rupee(s.monthly), "—", "—", "—", null];
    }
    const p = s.pick;
    const name = h("div", {}, fundName(p), h("div", { class: "muted small" }, s.reason),
      s.yours ? h("div", { class: "muted small" }, "Your fund here: ", fundName(s.yours), " ranks " + s.yours.rank + " of " + s.compared + ".") : null,
      h("details", { class: "small" }, h("summary", {}, "Next best"), h("ul", {}, s.top.filter((f) => f.code !== p.code).slice(0, 4).map((f) => h("li", {}, fundName(f), " (rank " + f.rank + ", " + pct(f.window_return) + " a year)")))));
    return [part, name, h("strong", {}, rupee(s.monthly)), pct(p.window_return), pct(p.rolling_worst), pct(p.worst_fall), graphsButton(p.code)];
  });
}

function guideResults(d) {
  const out = [];
  out.push(card("Where your rules put " + rupee(d.monthly) + " a month",
    named(table(["Part", "Fund", "₹ a month", d.window + "Y a year", "Weakest 3Y", "Worst fall", ""], slotRows(d))),
    d.complete ? h("div", {}, h("button", { type: "button", class: "primary", onclick: attempt(async () => {
      const chosen = {};
      for (const s of d.slots) chosen[s.pick.code] = (chosen[s.pick.code] || 0) + s.monthly;
      await api("/api/explore/basket", { method: "PUT", json: { items: Object.entries(chosen).map(([code, monthly]) => ({ code, monthly })) } });
      location.hash = "#/plan";
    }) }, "Open this as my plan")) : null,
    plain("Before putting money in, check each fund on Groww for expense ratio, exit load, holdings and a change of fund manager. The app does not know these.")));

  const picked = d.slots.filter((s) => s.pick);
  if (picked.length) out.push(h("div", { class: "wide" },
    card("How the money is split", chart({ tooltip: { trigger: "item", valueFormatter: (v) => rupee(v) }, series: [{ type: "pie", radius: ["46%", "70%"], label: { color: "#eceeee" }, data: picked.map((s) => ({ name: s.label, value: s.monthly })) }] }, "tall")),
    card("Chosen fund against the middle of its group, " + d.window + " years", bars(picked.map((s) => s.label), [
      { name: "Chosen fund", data: picked.map((s) => +s.pick.window_return.toFixed(1)) },
      { name: "Middle fund", data: picked.map((s) => +s.typical.window_return.toFixed(1)) }], "tall", (v) => pct(v)), plain("Return a year. A fund picked for a good past will always look good here."))));

  if (d.mix && d.mix.range) {
    out.push(card("What this split could become in " + d.horizon + " years", outcomeView(d.mix.range, d.mix.outcome, "this mix of funds"), plain("Worst fall of the mix in the history they share: " + pct(d.mix.worst_fall) + ".")));
    if (d.mix.backtest) out.push(card("If you had run this split as SIPs since " + d.mix.backtest.from, backtestChart(d.mix.backtest), plain("These funds were chosen knowing how they did, so this flatters them.")));
  } else if (d.mix) out.push(card("What this split could become", empty("The chosen funds share only " + d.mix.years_shared + " years of history, too little for a range.")));

  if (d.active.length) {
    const ranked = d.active.filter((f) => f.standing && f.standing.figures && f.standing.figures.window_return !== null);
    out.push(card("Your active SIPs now: " + rupee(d.running) + " a month",
      table(["Your fund", "₹ a month", "Group", "Rank", d.window + "Y a year", "Weakest 3Y", "Worst fall", ""], d.active.map((f) => {
        const s = f.standing, x = (s && s.figures) || {};
        const rank = !s ? "Not found in the AMFI list" : s.rank ? s.rank + " of " + s.of : s.pending ? "waiting for data" : s.why || "—";
        return [fundName(f), rupee(f.sip), s ? s.group.split(" - ").slice(-1)[0] : "—", rank, pct(x.window_return), pct(x.rolling_worst), pct(x.worst_fall), graphsButton(f.code)];
      })),
      ranked.length ? bars(ranked.map((f) => f.name), [{ name: "Your fund", data: ranked.map((f) => +f.standing.figures.window_return.toFixed(1)) }, { name: "Middle of its group", data: ranked.map((f) => (f.standing.typical.window_return === undefined ? null : +f.standing.typical.window_return.toFixed(1))) }], "tall", (v) => pct(v)) : null));
  } else out.push(card("Your active SIPs now", empty("No running SIP is recorded. Add your funds under Your funds, or import your Groww holdings.")));

  if (d.changes.length) out.push(card("Side by side: now and by your rules",
    table(["Fund", "Now", "By your rules", "Difference", ""], d.changes.map((c) => [fundName(c), rupee(c.now), rupee(c.rules), signed(c.change), c.label])),
    plain("A difference is not a reason on its own to switch. Selling can cost tax and exit load, and rankings change from month to month.")));
  return out;
}

async function guidePage() {
  const info = await api("/api/explore/categories");
  const head = [h("h1", {}, "Where to invest"), h("p", { class: "muted" }, "The app scans the funds by itself and applies your rules. This is arithmetic on past data, not advice from a licensed adviser, and no return is promised."), autoBox()];
  if (!info.total) {
    const get = attempt(async () => { await api("/api/explore/refresh", { method: "POST" }); route(); });
    if (!tried.has("catalogue")) { tried.add("catalogue"); setTimeout(get, 0); }
    return head.concat(card("Getting the fund list", h("p", {}, "It downloads by itself and takes a few seconds."), h("div", {}, h("button", { type: "button", onclick: get }, "Try again"))));
  }

  const monthly = h("input", { type: "number", min: 0, step: 500, value: guideState.monthly === null ? "" : guideState.monthly, placeholder: "your SIP total" });
  const years = h("input", { type: "number", min: 1, max: 40, value: guideState.years, class: "tiny" });
  const keep = h("input", { type: "checkbox" });
  keep.checked = guideState.keep;
  const progress = h("div", {}), results = h("div", { class: "stack" }), rules = h("div", {});
  let timer = null, shown = "";

  // If the update job is already working it fetches these first, so do not download them twice.
  const fetchIfIdle = attempt(async () => {
    if ((await api("/api/auto/status")).running) { tried.delete("guide"); return; }
    await fetchMissing();
  });

  const fetchMissing = attempt(async () => {
    await waitForIdle(progress);
    if (!progress.isConnected) return;
    await api("/api/guide/load", { method: "POST" });
    await waitForDownload(progress, null);
    if (progress.isConnected) await load();
  });

  const load = attempt(async () => {
    clearTimeout(timer);
    Object.assign(guideState, { monthly: monthly.value === "" ? null : +monthly.value, years: +years.value || 10, keep: keep.checked });
    const q = new URLSearchParams({ years: guideState.years, keep: guideState.keep });
    if (guideState.monthly !== null) q.set("monthly", guideState.monthly);
    const d = await api("/api/guide?" + q);
    if (monthly.value === "") monthly.value = d.monthly;
    const next = JSON.stringify(d);
    if (next !== shown) { // redraw only when something changed, so charts do not flicker
      shown = next;
      const waiting = d.waiting.length ? card("Still collecting data", h("p", {}, d.waiting.length + " funds this page needs are not downloaded yet. It fetches them by itself and fills in below."), h("div", {}, h("button", { type: "button", onclick: fetchMissing }, "Try again now"))) : null;
      results.replaceChildren(...[waiting].concat(guideResults(d)).filter(Boolean));
      rules.replaceChildren(rulesBox(d, load));
      disposeCharts();
    }
    if (!d.waiting.length) progress.replaceChildren();
    else if (!tried.has("guide")) { tried.add("guide"); setTimeout(fetchIfIdle, 0); }
    if (!d.complete) timer = setTimeout(() => { if (results.isConnected) load(); }, 20000);
  });

  const found = h("div", {});
  const text = h("input", { type: "search", placeholder: "Type a fund name, for example parag parikh", class: "long", "aria-label": "Fund name" });
  const search = attempt(async () => {
    if (text.value.trim().length < 2) { found.replaceChildren(plain("Type at least two letters.")); return; }
    const list = await api("/api/explore/search?" + new URLSearchParams({ q: text.value.trim() }));
    found.replaceChildren(list.length ? table(["Fund", "Group", ""], list.slice(0, 12).map((s) => [fundLink(s), shortCategory(s.category), h("a", { class: "button primary", href: "#/scheme/" + s.code }, "Expected range and graphs")])) : empty("No fund matches."));
  });

  setTimeout(load, 0);
  return head.concat(
    card("Check a fund", h("form", { class: "row", onsubmit: search }, field("Fund", text), h("button", { class: "primary", type: "submit" }, "Find")), found),
    card("Your amount", h("form", { class: "row", onsubmit: load }, field("Monthly ₹", monthly), field("Years until you need it", years), h("label", { class: "check" }, keep, "Keep my active fund if it ranks in the top third"), h("button", { class: "primary", type: "submit" }, "Update"))),
    progress, results, rules);
}

function rulesBox(d, reload) {
  const inputs = {};
  const labels = { nifty: "Nifty 50 index", flexi: "Flexi cap", mid: "Mid cap", small: "Small cap" };
  for (const k of Object.keys(labels)) inputs[k] = h("input", { type: "number", min: 0, max: 100, step: 5, value: d.split[k], class: "tiny" });
  return h("details", { class: "card" }, h("summary", {}, "The rules used, and how to change them"),
    h("ul", {}, d.notes.map((n) => h("li", {}, n)),
      h("li", {}, "In each part, funds are compared over " + d.window + " years and scored with the weights under All funds."),
      h("li", {}, "A short duration debt fund that moved more than 1% in a single day in those years is not picked: that usually means a bond default or a recovery."),
      h("li", {}, "Change the target mix under Data and backup. Direct stocks are not part of this page.")),
    h("p", {}, "How the equity money is divided, % (an example split; must add to 100):"),
    h("form", { class: "row", onsubmit: attempt(async () => { await api("/api/guide/split", { method: "PUT", json: Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, +i.value || 0])) }); toast("Saved"); await reload(); }) },
      Object.entries(labels).map(([k, label]) => field(label, inputs[k])), h("button", { type: "submit" }, "Save split")));
}

// The detailed view on a fund's own page.
const outlookState = { monthly: 5000, lump: 0, years: 5 };
function outlookSection(code) {
  const monthly = h("input", { type: "number", min: 0, step: 500, value: outlookState.monthly });
  const lump = h("input", { type: "number", min: 0, step: 10000, value: outlookState.lump });
  const years = h("input", { type: "number", min: 1, max: 40, value: outlookState.years, class: "tiny" });
  const results = h("div", { class: "stack" });
  const load = attempt(async () => {
    Object.assign(outlookState, { monthly: +monthly.value || 0, lump: +lump.value || 0, years: +years.value || 5 });
    const d = await api("/api/explore/fund/" + code + "/outlook?" + new URLSearchParams(outlookState));
    if (!d.available) return;
    const out = [], s = d.standing;
    out.push(h("div", { class: "note" }, s.rank ? "Ranks " + s.rank + " of " + s.of + " in " + s.group.split(" - ").slice(-1)[0] + " over 5 years, on your weights." : s.pending ? "Its rank appears once " + s.pending + " more funds in its group are downloaded." : "Not ranked: it needs 5 years of history and other funds to compare with."));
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
  });
  setTimeout(load, 0);
  return [card("Try an amount", h("form", { class: "row", onsubmit: load }, field("Monthly ₹", monthly), field("One-time ₹", lump), field("Years", years), h("button", { class: "primary", type: "submit" }, "Show"))), results];
}
