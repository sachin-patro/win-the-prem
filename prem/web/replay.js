const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const count = (n, noun) => `${n} ${noun}${n === 1 ? "" : "s"}`;
const lower = (s) => s[0].toLowerCase() + s.slice(1);
const capital = (s) => s[0].toUpperCase() + s.slice(1);
const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
const ordinal = (n) => n + ((!(n > 10 && n < 14) && { 1: "st", 2: "nd", 3: "rd" }[n % 10]) || "th");
const list = (items) => (items.length < 2 ? items.join("") : items.slice(0, -1).join(", ") + " and " + items.at(-1));

const managers = {
  strongest: "Strongest XI",
  adaptive: "Baseline manager",
  human: "Human manager",
};
const cases = { protect: "Protect a lead", press: "Beat the press", chase: "Chase an equalizer" };
const words = {
  press: { high: "high press", balanced: "balanced press", low: "low press" },
  route: { wide: "attack down the wings", central: "attack through the middle", direct: "play direct" },
  cover: { left: "protect the left", right: "protect the right", center: "protect the middle", balanced: "cover both sides" },
};
const tactics = {
  formation: ["Formation", (v) => v],
  press: ["Pressing", (v) => capital(words.press[v])],
  route: ["Attack", (v) => capital(words.route[v])],
  cover: ["Defense", (v) => capital(words.cover[v])],
  outlet: ["Counterattack", (v) => (v ? "Keep a forward up" : "Everyone defends")],
};

let data, run, club;
let shown = "all"; // the match filter in use

// Dark enough for white text.
const colors = {
  ARS: "#c8102e", AVL: "#670e36", BHA: "#0057b8", BOU: "#b50e12", BRE: "#c8102e", CHE: "#034694", COV: "#0b6fa4", CRY: "#1b458f",
  EVE: "#003399", FUL: "#1d1d1f", HUL: "#a85400", IPS: "#1f3f94", LEE: "#1d428a", LEI: "#003090", LIV: "#b5121b", MCI: "#1a699f",
  MUN: "#b81420", NEW: "#241f20", NFO: "#c00d1e", SOU: "#c4161f", SUN: "#c8142b", TOT: "#132257", WHU: "#7a263a", WOL: "#231f20",
};

const clubName = (code) => esc(data.clubs[code] || code);
const crest = (code) =>
  `<span class="crest">${data.crests[code] ? `<img src="${data.crests[code]}" alt="">` : esc(code)}</span>`;
const manager = () => esc(managers[run.manager] || run.label);
const us = (g) => (g.away === club ? 1 : 0);
const opponent = (g) => (us(g) ? g.home : g.away);
const anyone = (g, id) => esc(g.starting[0].names?.[id] || g.starting[1].names?.[id] || id);
const surname = (name) => name.match(/ ((?:van|de|dos|da|el|le) \S+)$/i)?.[1] || name.split(" ").at(-1);
const at = (d) => d.observation.minute || 0;
const trading = (d) => d.observation.phase === "window";
const kickingOff = (d) => d.observation.phase === "prematch";
const live = (d) => !trading(d) && !kickingOff(d);

// What a decision changed. Kickoff plans are compared with the last kickoff plan.

const known = (d) => {
  const o = d.observation;
  // A transfer window lists other clubs' players in rows.
  const listed = Object.entries(o.window?.market?.clubs || {}).flatMap(([club, rows]) =>
    rows.map((row) => ({ ...Object.fromEntries(o.window.market.columns.map((c, i) => [c, row[i]])), club })),
  );
  const people = [...listed, ...(o.squad || []), ...(o.market || []), ...(o.xi || []), ...(o.bench || []), ...(o.forced || [])];
  return new Map(people.map((p) => [String(p.id), p]));
};
const person = (people, id) => people.get(String(id)) || { name: String(id) };
function changed(d, before) {
  const a = d.action;
  const old = live(d) ? d.observation.plan : before?.action;
  const keys = Object.keys(tactics).filter((k) => a[k] != null && (!old || a[k] !== old[k]));
  return { old, keys, subs: a.subs || [], sign: a.sign, moved: live(d) && a.slots ? 1 : 0 };
}
const money = (n) => `£${n}m`;
const outcome = (r) => {
  const name = `<b>${esc(r.name)}</b>`;
  if (r.outcome === "Signed.") return `${name} signed from ${clubName(r.club)} for ${money(r.fee)}`;
  if (r.outcome === "Sold.") return `${name} sold to ${clubName(r.club)} for ${money(r.fee)}`;
  const who = r.kind === "buy" ? `${name}, ${money(r.bid)} bid to ${clubName(r.club)}` : `${name}, wanted by ${clubName(r.club)}`;
  const reply = r.counter == null ? "" : r.kind === "buy" ? ` It would accept ${money(r.counter)}.` : ` It now offers ${money(r.counter)}.`;
  return `${who}: ${lower(esc(r.outcome))}${reply}`;
};
const outcomes = (o) => (o.window?.results || []).map((r) => `<li>${outcome(r)}</li>`).join("");
const offers = (o) => (o.window?.offers || []).map((x) => `${clubName(x.club)} offer ${money(x.offer)} for ${esc(x.name)}`);
// Completed deals of the managed club in a match's transfer window.
const deals = (w) =>
  w.decisions
    .filter((d) => !live(d))
    .flatMap((d) => (d.observation.window?.results || []).filter((r) => r.fee != null))
    .map((r) => `${r.kind === "buy" ? "Signed" : "Sold"} ${esc(surname(r.name))} for ${money(r.fee)}`);
function tradeTitle(d) {
  const a = d.action;
  if (d.observation.window.stage === "enter") return a.enter ? "Entered the transfer market" : "Stayed out of the transfer market";
  const people = known(d);
  const names = (deals) => list(deals.map((x) => surname(person(people, x.id).name)));
  const parts = [];
  if (a.buy?.length) parts.push(`bid for ${names(a.buy)}`);
  const accepted = (a.sell || []).filter((x) => x.accept);
  const asked = (a.sell || []).filter((x) => x.ask != null);
  if (accepted.length) parts.push(`agreed to sell ${names(accepted)}`);
  if (asked.length) parts.push(`asked for more for ${names(asked)}`);
  return parts.length ? capital(parts.join(", ")) : "Left the transfer market";
}
function title(d, before) {
  if (trading(d)) return tradeTitle(d);
  const c = changed(d, before);
  const parts = c.keys.map((k) =>
    k === "formation" ? d.action[k] : k === "outlet" ? (d.action[k] ? "keep a forward up" : "everyone defends") : words[k][d.action[k]],
  );
  if (!live(d)) {
    if (!c.old) return "Set the opening plan";
    if (c.sign) parts.unshift(`sign ${surname(person(known(d), c.sign).name)}`);
    return parts.length ? capital(parts.join(", ")) : "Same tactics as last match";
  }
  if (c.subs.length) parts.unshift(count(c.subs.length, "substitution"));
  if (c.moved) parts.push("positions moved");
  return parts.length ? capital(parts.join(", ")) : "Kept the plan";
}
const edits = (visit) => (visit ? visit.before !== visit.after : false);

// Every step of the season in order. A step is a decision or a full-time review.

let steps = [];
function index(weeks) {
  steps = [];
  let kickoff;
  weeks.forEach((w, k) => {
    w.steps = w.decisions.map((d) => {
      const o = d.observation;
      d.errors ||= [];
      // Older runs and saved situations list players without names.
      for (const p of [...(o.squad || []), ...(o.xi || []), ...(o.bench || []), ...(o.forced || [])]) p.name ||= anyone(w.game, p.id);
      const before = kickingOff(d) ? kickoff : undefined;
      if (kickingOff(d)) kickoff = d;
      return { k, w, d, before, visit: d.notebook, title: title(d, before) };
    });
    const review = w.decisions.at(-1).review;
    if (review) w.steps.push({ k, w, visit: review, title: "Reviewed the match", review: true });
    w.steps.forEach((s, i) => Object.assign(s, { i, edited: edits(s.visit), rejected: s.review ? 0 : s.d.errors.length }));
    steps.push(...w.steps);
  });
}

// Season

const filters = { all: "All", W: "Won", D: "Drawn", L: "Lost" };
const kept = (w) => shown === "all" || letter(w.game) === shown;
// Season rows name only the opponent, so the managed club's goals come first.
const score = (g) => (us(g) ? [...g.score].reverse() : g.score).join("–");
const letter = (g) => {
  const gap = g.score[us(g)] - g.score[1 - us(g)];
  return gap > 0 ? "W" : gap < 0 ? "L" : "D";
};
const stat = (value, name) => `<div><dt>${name}</dt><dd>${value}</dd></div>`;
const comparison = () => {
  if (!data.baseline) return "";
  const base = data.baseline.at(-1).pts;
  const gap = run.weeks.at(-1).row.pts - base;
  const size = count(Math.abs(gap), "point");
  return `${gap ? `${size} ${gap > 0 ? "more" : "fewer"} than` : "Level with"} the baseline manager, who got ${base} with the same club and fixtures.`;
};
function seasonHero() {
  const row = run.weeks.at(-1).row;
  return `<header class="hero"><div class="wrap">
  <div class="club">${crest(club)}<div><h1>${clubName(club)}</h1><p>Managed by ${manager()} for ${run.weeks.length === 1 ? "one simulated match" : `${run.weeks.length} simulated matches`}</p></div></div>
  <div class="totals"><div class="points"><b>${row.pts}</b><span>${row.pts === 1 ? "point" : "points"}</span></div>
  <dl>${stat(ordinal(row.rank), "Position")}${stat(row.w, "Won")}${stat(row.d, "Drawn")}${stat(row.l, "Lost")}${stat(signed(row.gd), "Goal difference")}</dl></div>
  ${data.baseline ? `<p class="versus-base">${comparison()}</p>` : ""}</div></header>`;
}
function health() {
  const r = run.result;
  // Replies name the exact model version that answered.
  const models = [...new Set(steps.flatMap((s) => (s.visit?.replies || []).map((x) => x.model)).filter(Boolean))];
  const scored = data.pair?.delta != null;
  const facts = [
    data.baseline && ["Benchmark score", scored ? signed(data.pair.delta) : "Not scored"],
    data.n > 1 && data.mean != null && [`Average of ${data.n} seasons`, signed(data.mean)],
    !run.rules && ["Model", esc(models.join(", ") || run.label)],
    run.started && ["Run on", new Date(run.started).toLocaleDateString("en-US", { dateStyle: "medium" })],
    ["Decisions", r.decisions],
    !run.rules && ["Rejected answers", r.invalid ?? 0],
    !run.rules && r.calls != null && ["Model calls", r.calls],
    !run.rules && ["Cost", r.cost == null ? "Not reported" : "$" + r.cost.toFixed(2)],
    ["Players", run.settings.roster === "2026-27" ? "2026/27 squads" : "Simulated"],
    ["Seed", run.settings.seed],
  ];
  const note = !data.baseline
    ? ""
    : scored
      ? "The benchmark score is points minus the baseline manager’s points."
      : esc(data.pair.exclusion || "Only full 38-match seasons are scored.");
  return `<section class="run"><h2>About this run</h2><dl class="facts">${facts
    .filter(Boolean)
    .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("")}</dl>${note ? `<p class="key">${note}</p>` : ""}</section>`;
}
function chart() {
  const n = run.weeks.length;
  if (n < 3) return "";
  const mine = run.weeks.map((w) => w.row.pts);
  const base = data.baseline?.map((r) => r.pts);
  const top = Math.max(...mine, ...(base || []), 10);
  const step = top > 60 ? 25 : 10;
  const max = Math.ceil(top / step) * step;
  const x = (i) => (100 * i) / (n - 1);
  const y = (v) => 100 - (100 * v) / max;
  const path = (points) => points.map((v, j) => `${x(j)},${y(v)}`).join(" ");
  const line = (points, style) => `<polyline points="${path(points)}" fill="none" ${style} stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
  const ticks = [0, 1, 2, 3, 4].map((q) => Math.round((q * (n - 1)) / 4));
  return `<section><h2>Points after each match</h2>
  <div class="legend"><span><i></i>${manager()}</span>${base ? '<span><i class="base"></i>Baseline manager</span>' : ""}</div>
  <div class="chart">
  ${Array.from({ length: max / step + 1 }, (_, i) => `<div class="grid" style="top:${y(i * step)}%"><span>${i * step}</span></div>`).join("")}
  ${[...new Set(ticks)].map((i) => `<span class="tick" style="left:${x(i)}%">${i ? i + 1 : "Match 1"}</span>`).join("")}
  <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,100 ${path(mine)} 100,100" fill="var(--club)" opacity=".07"/>
  ${base ? line(base, 'stroke="#8b94a1" stroke-width="2" stroke-dasharray="5 4"') : ""}${line(mine, 'stroke="var(--club)" stroke-width="2.5"')}</svg>
  ${run.weeks
    .map((w, i) => {
      const g = w.game;
      return `<a href="#match-${i + 1}" tabindex="-1" style="left:${x(i)}%;width:${100 / (n - 1)}%" aria-label="Match ${i + 1}"><span class="tip ${x(i) < 35 ? "left" : x(i) > 65 ? "right" : ""}">Match ${i + 1}, ${clubName(opponent(g))} ${score(g)}<br>${manager()} ${w.row.pts}${base ? `<br>Baseline manager ${base[i]}` : ""}</span></a>`;
    })
    .join("")}</div></section>`;
}
// What the manager did between kickoff and full time, such as "3 substitutions at 60′".
const moves = (w) =>
  w.steps.filter((s) => !s.review && live(s.d) && s.title !== "Kept the plan").map((s) => `${esc(s.title)} at ${at(s.d)}′`);
function matches() {
  return run.weeks
    .map((w, k) => {
      if (!kept(w)) return "";
      const g = w.game;
      const result = letter(g);
      const kickoff = w.decisions.find(kickingOff) || w.decisions[0];
      const traded = deals(w);
      const rejected = w.steps.reduce((sum, s) => sum + s.rejected, 0);
      const did = moves(w);
      return `<a class="row" href="#match-${k + 1}"><span class="soft num">${k + 1}</span>${crest(opponent(g))}
      <span class="who">${clubName(opponent(g))} <span class="soft">${us(g) ? "away" : "home"}</span></span>
      <span class="result num"><b>${score(g)}</b><i class="${result}">${result}</i></span>
      <span class="idea">${kickoff.reason ? esc(kickoff.reason) : capital(plan(kickoff.action))}${traded.length ? `<br><span class="soft">${traded.join(". ")}.</span>` : ""}</span>
      <span class="did"><span class="${did.length ? "" : "soft"}">${did.join("<br>") || "No changes"}</span>${rejected ? `<span class="bad">${count(rejected, "rejected answer")}</span>` : ""}</span></a>`;
    })
    .join("");
}
function seasonPage() {
  const chips = Object.entries(filters)
    .map(([key, name]) => {
      const n = run.weeks.filter((w) => key === "all" || letter(w.game) === key).length;
      return `<button data-show="${key}" aria-pressed="${shown === key}">${name} <span>${n}</span></button>`;
    })
    .join("");
  return `${seasonHero()}${tabs("season")}<div class="wrap">
  ${run.manager === "fake" ? '<p class="notice">This is a test run. Its thinking was written by fixed rules, not by an AI model.</p>' : ""}
  <div class="top">${chart()}${health()}</div>
  <section class="matches"><header><h2>Matches</h2>${run.weeks.length > 1 ? `<div class="chips">${chips}</div>` : ""}</header>
  <div class="row head"><span></span><span></span><span>Opponent</span><span>Result</span><span>Plan before kickoff</span><span>Changes during the match</span></div>
  <div id="matches">${matches()}</div></section></div>`;
}

// Transfers

const roles = { G: "Goalkeeper", D: "Defender", M: "Midfielder", F: "Forward" };
const tabs = (open) =>
  run.transfers?.length
    ? `<nav class="tabs"><div class="wrap">${[["season", "Season"], ["transfers", "Transfers"]]
        .map(([key, name]) => `<a href="#${key}"${key === open ? ' aria-current="page"' : ""}>${name}</a>`)
        .join("")}</div></nav>`
    : "";
function dealRow(d) {
  const from = d.club ? `${d.kind === "buy" ? "from" : "to"} ${clubName(d.club)}` : "from outside the league";
  const goals = d.goals ? `, ${count(d.goals, "goal")}` : "";
  return `<li class="deal"><span>${d.club ? crest(d.club) : ""}</span>
  <p><b>${esc(d.name)}</b> <span class="soft">${from}</span><br><span class="soft">${roles[d.role]}, rated ${d.rating}</span></p>
  <p class="num"><b>${money(d.fee)}</b>${d.price == null ? "" : `<br><span class="soft">asking price ${money(d.price)}</span>`}</p>
  <p>Started ${d.starts} of ${d.matches}${goals}<br><span class="soft">for ${clubName(d.kind === "buy" ? club : d.club)} from match ${d.week}</span></p></li>`;
}
// Talks that failed: what was on the table and the last answer.
function missedRow(t) {
  const terms =
    t.kind === "buy"
      ? `bid ${money(t.bid)} to ${clubName(t.club)}. ${esc(t.outcome)}${t.counter == null ? "" : ` It would accept ${money(t.counter)}.`}`
      : `${clubName(t.club)} offered ${money(t.offer)}. ${esc(t.outcome)}`;
  return `<li><b>${esc(t.name)}</b>: ${terms}</li>`;
}
function windowSection(w) {
  const group = (kind, name) => {
    const deals = w.deals.filter((d) => d.kind === kind);
    return deals.length ? `<h3>${name}</h3><ul>${deals.map(dealRow).join("")}</ul>` : "";
  };
  const missed = (kind, name) => {
    const talks = w.missed.filter((t) => t.kind === kind);
    return talks.length ? `<details><summary>${name} (${talks.length})</summary><ul class="missed">${talks.map(missedRow).join("")}</ul></details>` : "";
  };
  const balance = w.before == null || w.after == null ? "" : `<p class="soft">Budget ${money(w.before)} before, ${money(w.after)} after</p>`;
  const quiet = !w.entered ? "The manager stayed out of the market." : w.deals.length ? "" : "The manager entered the market but no deal went through.";
  return `<section class="window"><header><div><h2>Before match ${w.week}</h2>${balance}</div><a href="#match-${w.week}">See its decisions</a></header>
  ${quiet ? `<p class="none">${quiet}</p>` : ""}${group("buy", "Signed")}${group("sell", "Sold")}
  ${w.entered ? missed("buy", "Bids that failed") + missed("sell", "Offers that didn’t lead to a sale") : ""}</section>`;
}
function transfersPage() {
  const deals = run.transfers.flatMap((w) => w.deals);
  const total = (kind) => {
    const made = deals.filter((d) => d.kind === kind);
    return `${made.length} for ${money(made.reduce((sum, d) => sum + d.fee, 0))}`;
  };
  return `${seasonHero()}${tabs("transfers")}<div class="wrap transfers">
  <dl class="facts"><div><dt>Signed</dt><dd>${total("buy")}</dd></div><div><dt>Sold</dt><dd>${total("sell")}</dd></div></dl>
  ${run.transfers.map(windowSection).join("")}</div>`;
}

// Match

function moments(w) {
  const g = w.game;
  const goals = [0, 0];
  return g.events.flatMap((e) => {
    const code = e.team ? g.away : g.home;
    const who = e.player && anyone(g, e.player);
    if (e.outcome === "goal") {
      goals[e.team]++;
      return [{ minute: e.minute, code, kind: "goal", scorer: who, team: e.team, goal: true, text: `${who} scores, ${goals.join("–")}` }];
    }
    if (e.kind === "red") return [{ minute: e.minute, code, kind: "red", text: `${who} sent off${e.second ? " (second yellow)" : ""}` }];
    if (e.kind === "yellow") return [{ minute: e.minute, code, kind: "yellow", text: `${who} booked` }];
    if (e.kind === "injury") return [{ minute: e.minute, code, text: `${who} injured` }];
    if (e.kind === "emergency") {
      const on = (e.subs || []).map(([off, sub]) => `${anyone(g, sub)} on for ${anyone(g, off)}`);
      return [{ minute: e.minute, code, text: on.length ? `Forced change: ${on.join(", ")}` : `Playing on with ${count(e.xi.length, "player")}` }];
    }
    return [];
  });
}
const fact = (name, text) => (text ? `<div><dt>${name}</dt><dd>${text}</dd></div>` : "");
const plan = (p) => `${esc(p.formation)}, ${words.press[p.press]}, ${words.route[p.route]}`;
const spots = {
  GK: [50, 90], LB: [12, 70], LCB: [37, 73], RCB: [63, 73], RB: [88, 70],
  LM: [12, 42], LCM: [32, 47], CDM: [50, 54], CAM: [50, 35], RCM: [68, 47], RM: [88, 42],
  LW: [16, 20], LS: [36, 15], ST: [50, 13], RS: [64, 15], RW: [84, 20],
};
function pitch(players, fresh = new Set()) {
  const rows = { G: 90, D: 71, M: 44, F: 16 };
  const lines = {};
  players.forEach((p) => p.slot || (lines[p.role] ||= []).push(p));
  return `<div class="pitch">${players
    .map((p) => {
      const line = lines[p.role];
      const [x, y] = spots[p.slot] || [(100 * (line.indexOf(p) + 1)) / (line.length + 1), rows[p.role]];
      const fit = p.fit == null ? "–" : Math.round(p.fit);
      return `<div class="man ${fresh.has(String(p.id)) ? "moved" : fit < 70 ? "tired" : ""}" style="left:${x}%;top:${y}%" title="${esc(p.name)}, ${fit}% fit"><b>${fit}</b><span>${esc(surname(p.name || String(p.id)))}</span></div>`;
    })
    .join("")}</div>`;
}
const span = ([from]) => (from <= 1 ? "kickoff" : from === 46 ? "half-time" : `${from - 1}′`);
function situation(s) {
  const o = s.d.observation;
  const g = s.w.game;
  if (trading(s.d)) {
    const window = o.window;
    return `<dl class="facts">
    ${fact("Transfer budget", money(o.budget))}
    ${fact("Players aged 22 or over", `${window.seniors} of ${window.senior_limit} allowed`)}
    ${fact("Sales left", String(window.sales_left))}
    ${fact("Offers for its players", offers(o).join("<br>") || "None")}
    ${fact("Players listed by other clubs", window.market && String(Object.values(window.market.clubs).flat().length))}</dl>`;
  }
  if (kickingOff(s.d)) {
    const out = o.squad.filter((p) => p.out);
    const rows = o.table || [];
    const place = (code) => {
      const r = rows.find((r) => r.club === code);
      return r && r.p ? `${ordinal(r.rank)}, ${count(r.pts, "point")}` : "";
    };
    const last = o.recent?.at(-1);
    return `<dl class="facts">
    ${fact("Opponent", `${clubName(o.opponent)}, ${o.home ? "at home" : "away"}`)}
    ${fact("What scouts expect", plan(o.scout))}
    ${fact("League position", place(club) && `${clubName(club)} ${place(club)}<br>${clubName(o.opponent)} ${place(o.opponent)}`)}
    ${fact("Last match", last && `${clubName(last[0])} ${last[2]}–${last[3]} ${clubName(last[1])}`)}
    ${fact("Unavailable", out.length ? esc(list(out.map((p) => surname(p.name)))) : "Nobody")}
    ${fact("Transfer budget", o.budget == null ? "" : `£${o.budget}m`)}
    ${o.short_rest ? fact("Rest", "Short turnaround before the next match") : ""}</dl>`;
  }
  const [a, b] = o.score;
  const why = { injury: "Injury", red: "Red card", late_goal: "Late goal" };
  const extra = (o.reasons || []).filter((r) => why[r]).map((r) => why[r]);
  const r = o.recent;
  return `<dl class="facts">
  ${fact("Score", `${a === b ? "Level" : a > b ? "Leading" : "Trailing"} ${a}–${b}${o.counts[0] < 11 || o.counts[1] < 11 ? `, ${o.counts.join(" players against ")}` : ""}`)}
  ${fact("Why this stop", extra.join(", "))}
  ${fact(`Since ${o.recent_minutes ? span(o.recent_minutes) : "the last decision"}`, r && `Shots ${r.us.shots}–${r.them.shots}<br>Expected goals ${r.us.xg.toFixed(2)}–${r.them.xg.toFixed(2)}`)}
  ${fact(clubName(o.opponent.club || opponent(g)), plan(o.opponent))}
  ${fact("Substitutions left", String(o.subs))}
  ${fact("Injured now", (o.forced || []).length ? esc(list(o.forced.map((p) => surname(p.name)))) : "")}</dl>
  ${pitch(o.xi)}<p class="key">Numbers show fitness in percent. <span><i class="tired"></i>Under 70</span><br>Scores and shots here put ${clubName(club)} first.</p>`;
}
const asked = (q) => {
  if (!q || typeof q !== "object") return "Sent an unclear notebook request";
  if (q.op === "report") return q.week ? `Looked up the report from match ${esc(q.week)}` : `Looked up the last meeting with ${clubName(q.opponent)}`;
  return (
    {
      reflect: "Asked to see the full-time report",
      read: "Reread the notebook",
      search: `Searched the notebook for “${esc(q.find)}”`,
      append: "Added to the notebook",
      write: "Rewrote the notebook",
      replace: "Edited the notebook",
      done: "Finished the review",
    }[q.op] || "Sent an unclear notebook request"
  );
};
// Every reply in order, with what it did: a notebook request, a rejection or the final action.
function reasoning(s) {
  const visit = s.visit;
  const replies = visit?.replies || [];
  const events = [...(visit?.events || [])];
  const errors = s.review ? [] : [...s.d.errors];
  const parts = [];
  const thought = (text, did, bad) =>
    parts.push(`<div class="thought ${bad ? "bad" : ""}">${text ? `<p>${esc(text)}</p>` : ""}${did ? `<p class="did">${did}</p>` : ""}</div>`);
  const event = (e) => asked(e.request) + (e.result.error ? `, which failed: ${esc(e.result.error)}` : "");
  const reject = (e) => `Answer rejected: ${esc(String(e.error).split("\n")[0])}`;
  for (const r of replies) {
    let answer;
    try {
      answer = JSON.parse(r.answer);
    } catch {}
    if (answer && typeof answer === "object" && "notebook" in answer && events.length) thought(r.reasoning, event(events.shift()));
    else if (errors.length) thought(r.reasoning, reject(errors.shift()), true);
    else if (r.reasoning) thought(r.reasoning, "");
  }
  // Runs without saved replies still show what was requested and rejected.
  events.forEach((e) => thought("", event(e)));
  errors.forEach((e) => thought("", reject(e), true));
  if (s.d?.note) parts.push(`<div class="thought"><p>${esc(s.d.note)}</p><p class="did">Note left for its next turn</p></div>`);
  const silent = !replies.some((r) => r.reasoning);
  return parts.join("") + (silent ? `<p class="soft">${replies.length ? "This model didn’t share its reasoning." : "This run didn’t save the agent’s reasoning."}</p>` : "");
}
// A line diff, using the longest common subsequence.
function diff(a, b) {
  const [x, y] = [a, b].map((t) => (t ? t.replace(/\n$/, "").split("\n") : []));
  const size = Array.from({ length: x.length + 1 }, () => new Uint32Array(y.length + 1));
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--) size[i][j] = x[i] === y[j] ? size[i + 1][j + 1] + 1 : Math.max(size[i + 1][j], size[i][j + 1]);
  const out = [];
  let [i, j] = [0, 0];
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) out.push(["", x[i++]]) && j++;
    else if (i < x.length && (j === y.length || size[i + 1][j] >= size[i][j + 1])) out.push(["cut", x[i++]]);
    else out.push(["add", y[j++]]);
  }
  return out;
}
const notebook = (s) => [s.visit.before, s.visit.after].map((version) => run.notebooks[version]);
function book(s) {
  const [before, after] = notebook(s);
  if (!before && !after) return '<p class="soft">The notebook was empty.</p>';
  return `<div class="book scroll" tabindex="0">${diff(before, after)
    .map(([kind, text]) => `<div class="${kind}">${esc(text)}</div>`)
    .join("")}</div>`;
}
// The change in a few words each, for the line under the decision's title.
function change(s) {
  const d = s.d;
  const people = known(d);
  if (trading(d)) {
    const bids = (d.action.buy || []).map((x) => {
      const p = person(people, x.id);
      return `<b>${esc(p.name)}</b> from ${clubName(p.club)}: bid ${money(x.bid)} <span class="soft">asking price ${money(p.price)}, rated ${p.rating}</span>`;
    });
    const sales = (d.action.sell || []).map((x) => {
      const offer = d.observation.window.offers.find((o) => String(o.id) === String(x.id));
      const verb = x.accept ? `accepted ${money(offer.offer)}` : `asked ${money(x.ask)}, up from ${money(offer.offer)}`;
      return `<b>${esc(offer.name)}</b> to ${clubName(offer.club)}: ${verb}`;
    });
    const items = [...bids, ...sales];
    return items.length ? `<ul class="changes">${items.map((i) => `<li>${i}</li>`).join("")}</ul>` : "";
  }
  const c = changed(d, s.before);
  const name = (id) => {
    const p = person(people, id);
    return `${esc(surname(p.name))}${live(d) && p.fit != null ? ` <span class="soft">${Math.round(p.fit)}%</span>` : ""}`;
  };
  const items = c.subs.map(([off, on]) => `<b>${name(on)}</b> on for ${name(off)}`);
  if (!live(d) && !c.old) items.push(capital(plan(d.action)));
  if (c.sign) items.push(`${esc(person(people, c.sign).name)} signed for £${person(people, c.sign).fee}m`);
  for (const k of c.keys) if (c.old?.[k] != null) items.push(`${tactics[k][1](d.action[k])} <span class="soft">before: ${lower(tactics[k][1](c.old[k]))}</span>`);
  if (c.moved) items.push(Object.entries(d.action.slots).filter(([, id]) => id).map(([slot, id]) => `${esc(slot)} ${name(id)}`).join(", "));
  // The title already names a single tactical change.
  if (items.length === 1 && c.keys.length === 1 && c.old) items[0] = `Before: ${lower(tactics[c.keys[0]][1](c.old[c.keys[0]]))}`;
  return items.length ? `<ul class="changes">${items.map((i) => `<li>${i}</li>`).join("")}</ul>` : "";
}
function lineup(s) {
  const d = s.d;
  const people = known(d);
  const slots = Object.fromEntries(Object.entries(d.slots || {}).map(([slot, id]) => [id, slot]));
  const past = s.before && new Set(s.before.action.xi.map(String));
  const fresh = new Set(past ? d.action.xi.map(String).filter((id) => !past.has(id)) : []);
  return `${pitch(d.action.xi.map((id) => ({ role: "M", ...person(people, id), id, slot: slots[id] })), fresh)}
  <p class="key">Numbers show fitness in percent. ${fresh.size ? `<span><i class="moved"></i>New to the lineup: ${fresh.size}</span>` : ""}</p>`;
}
const raw = (name, value) =>
  `<h4>${name}</h4><pre tabindex="0">${esc(typeof value === "string" ? value : JSON.stringify(value, null, 2))}</pre>`;
function exact(s) {
  const replies = s.visit?.replies || [];
  const looked = (s.visit?.events || []).filter((e) => ["report", "read", "search"].includes(e.request?.op));
  return `${s.review ? "" : raw("Exact input", s.d.observation)}
  ${replies.length ? raw("Raw answers", replies.map((r) => r.answer).join("\n\n")) : s.review ? "" : raw("Action", s.d.action)}
  ${looked.length ? raw("What it looked up", looked.map((e) => e.result)) : ""}`;
}

// Details stay closed until asked for, one at a time per decision.
const panels = {
  reasoning: ["Full reasoning", (s) => s.visit && !delegated(s), reasoning],
  saw: ["What it saw", (s) => !s.review, situation],
  lineup: ["Lineup", (s) => !s.review && kickingOff(s.d), lineup],
  notebook: ["Notebook", (s) => s.visit, book],
  raw: ["Raw data", () => true, exact],
};
// In some runs the agent only decides before kickoff and fixed rules play the match.
const delegated = (s) => !run.rules && s.d?.source === "adaptive";

function versus(w) {
  const g = w.game;
  const goals = [{}, {}];
  for (const e of moments(w)) if (e.goal) (goals[e.team][e.scorer] ||= []).push(e.minute + "′");
  const scorers = (team) => Object.entries(goals[team]).map(([name, minutes]) => `${surname(name)} ${minutes.join(", ")}`).join("<br>");
  const side = (code, team) => `<div>${crest(code)}<p><b>${clubName(code)}</b><span>${scorers(team)}</span></p></div>`;
  return `<div class="versus">${side(g.home, 0)}<strong>${g.score.join("–")}</strong>${side(g.away, 1)}</div>`;
}
// The left side of a row: what happened since the manager last decided.
function happened(w, from, to, s) {
  const g = w.game;
  if (s && !s.review && trading(s.d)) {
    const o = s.d.observation;
    const heading = o.window.stage === "enter" ? "Transfer window opens" : `Transfer window, round ${o.window.round} of ${o.window.rounds}`;
    // Round 1 opens with the offers already shown above it.
    const bids = o.window.stage === "trade" && o.window.round === 1 ? [] : offers(o);
    return `<h3>${heading}</h3><p>${money(o.budget)} to spend.</p>
    ${outcomes(o) ? `<ul class="changes">${outcomes(o)}</ul>` : ""}
    ${bids.length ? `<p class="soft">${bids.join("<br>")}</p>` : ""}`;
  }
  if (s && !s.review && !live(s.d)) {
    const o = s.d.observation;
    const rows = o.table || [];
    const place = (code) => {
      const r = rows.find((r) => r.club === code);
      return r?.p ? `, ${ordinal(r.rank)}` : "";
    };
    const out = o.squad.filter((p) => p.out).map((p) => surname(p.name));
    const traded = outcomes(o);
    return `<h3>Before kickoff</h3>${traded ? `<ul class="changes">${traded}</ul>` : ""}<p>${clubName(o.opponent)}${place(o.opponent)}, ${o.home ? "at home" : "away"}. Scouts expect ${plan(o.scout)}.</p>
    ${out.length ? `<p class="soft">Unavailable: ${esc(list(out))}</p>` : ""}`;
  }
  const within = (e) => e.minute > from && e.minute <= to;
  const seen = moments(w).filter(within);
  const shots = [0, 1].map((t) => g.events.filter((e) => within(e) && e.kind === "shot" && e.team === t).length);
  const goals = [0, 1].map((t) => g.events.filter((e) => e.minute <= to && e.outcome === "goal" && e.team === t).length);
  const tired = s && !s.review ? s.d.observation.xi.filter((p) => Math.round(p.fit) < 65).sort((a, b) => a.fit - b.fit) : [];
  const names = tired.slice(0, 3).map((p) => `${esc(surname(p.name))} ${Math.round(p.fit)}%`);
  const until = to > 90 ? "full time" : to === 45 ? "half-time" : to + "′";
  return `<h3>${from ? (from === 45 ? "Half-time" : from + "′") : "Kickoff"} to ${until}</h3><p class="now num">${goals.join("–")}</p>
  ${seen.length ? `<ul class="events">${seen.map((e) => `<li class="${e.kind || ""}"><span class="num">${e.minute}′</span><i></i>${crest(e.code)}<span>${e.text}</span></li>`).join("")}</ul>` : ""}
  <p class="soft">Shots ${shots.join("–")}${names.length ? `<br>Most tired: ${names.join(", ")}` : ""}</p>`;
}
// The right side of a row: what the manager made of it.
function decided(s) {
  const when = s.review ? "After the match" : trading(s.d) ? "Transfer window" : !live(s.d) ? "Before kickoff" : at(s.d) === 45 ? "At half-time" : `At ${at(s.d)}′`;
  const [before, after] = s.visit ? notebook(s) : [];
  const added = s.edited ? diff(before, after).filter(([kind, text]) => kind === "add" && text.trim()).map(([, text]) => text.replace(/^(- |#+ )/, "")) : [];
  const title = s.review ? (s.edited ? "Wrote in its notebook" : "Left its notebook as it was") : s.title;
  const quiet = title === "Kept the plan" || (s.review && !s.edited);
  const buttons = Object.entries(panels)
    .filter(([, [, has]]) => has(s))
    .map(([key, [name]]) => `<button data-panel="${key}" aria-expanded="false">${name}</button>`)
    .join("");
  return `<article class="${quiet ? "quiet" : ""}" data-step="${s.i}"><p class="when">${when}</p><h2>${esc(title)}</h2>
  ${s.d?.reason && !s.review ? `<p class="reason">${esc(s.d.reason)}</p>` : ""}
  ${s.review ? "" : change(s)}
  ${added.length ? `<blockquote>${s.review ? "" : "<b>Wrote in its notebook</b>"}${added.slice(0, 4).map((t) => `<p>${esc(t)}</p>`).join("")}${added.length > 4 ? '<p class="soft">More in the notebook</p>' : ""}</blockquote>` : ""}
  ${s.rejected ? `<p class="bad">${s.rejected === 1 ? "Its first answer was" : `Its first ${s.rejected} answers were`} rejected: ${esc(String(s.d.errors[0].error).split("\n")[0])}</p>` : ""}
  <div class="more">${buttons}</div><div class="panel" hidden></div></article>`;
}
function matchPage(w, bar) {
  let from = 0;
  const rows = w.steps.map((s) => {
    const to = s.review ? 120 : at(s.d);
    const row = `<li><section>${happened(w, from, to, s)}</section>${decided(s)}</li>`;
    from = to;
    return row;
  });
  if (from < 120) rows.push(`<li><section>${happened(w, from, 120)}</section></li>`);
  const silent = run.rules
    ? `${manager()} follows fixed rules, so there is no thinking to show.`
    : !w.steps.some((s) => s.d?.reason || s.visit?.replies?.some((r) => r.reasoning))
      ? "This run didn’t save the agent’s reasoning."
      : w.steps.some(delegated)
        ? "In this run the agent only decides before kickoff. Fixed rules play the match."
        : "";
  return `<header class="hero slim"><div class="wrap"><nav class="bar">${bar}</nav><h1 class="hidden">${clubName(w.game.home)} against ${clubName(w.game.away)}</h1>${versus(w)}</div></header>
  <div class="wrap story"><div class="lanes"><h2>What happened</h2><h2>What the manager ${run.rules ? "did" : "thought"}</h2></div>
  ${silent ? `<p class="notice">${silent}</p>` : ""}<ol>${rows.join("")}</ol></div>`;
}

// Saved match situations

function casesPage() {
  const n = data.cases[0].summary.rows.length;
  return `<header class="hero"><div class="wrap"><h1>Three match situations</h1><p class="versus-base">${manager()} makes one decision mid-match. Each match is then finished ${n} times with that decision and ${n} times without it.</p></div></header><div class="wrap cases">
  <div class="row case head"><span></span><span></span><span>Average points</span><span>With</span><span>Without</span></div>
  <div class="rows">${data.cases
    .map((c, i) => {
      const [a, b] = c.summary.means.points;
      return `<a class="row case" href="#case-${i + 1}"><span class="soft">${i + 1}</span>${crest("FUL")}<span>${cases[c.name]}</span><b class="num">${a.toFixed(2)}</b><span class="soft num">${b.toFixed(2)}</span></a>`;
    })
    .join("")}</div></div>`;
}

function render() {
  const [, kind, number] = location.hash.match(/^#(match|case)-(\d+)$/) || [];
  const k = number - 1;
  let html;
  if (data.cases) {
    const c = kind && data.cases[k];
    if (c) {
      run = c;
      index(c.weeks);
      html = matchPage(c.weeks[0], `<a href="#">← All situations</a><span>${cases[c.name]}. One of ${c.summary.rows.length} finishes.</span>`);
    } else html = casesPage();
  } else if (kind === "match" && run.weeks[k]) {
    const go = (i, text, rel) => (run.weeks[i] ? `<a rel="${rel}" href="#match-${i + 1}">${text}</a>` : "");
    html = matchPage(
      run.weeks[k],
      `<a href="#season">← Season</a><span class="end">Match ${k + 1} of ${run.weeks.length}</span>${go(k - 1, 'Previous<span class="wide"> match</span>', "prev")}${go(k + 1, 'Next<span class="wide"> match</span>', "next")}`,
    );
  } else if (location.hash === "#transfers" && run.transfers?.length) html = transfersPage();
  else html = seasonPage();
  document.documentElement.style.setProperty("--club", colors[club] || "#1d3a6e");
  $("content").innerHTML = html;
}

const isMatch = (hash) => /^#(match|case)-/.test(hash);
let last = "";
let seasonScroll = 0;
addEventListener("hashchange", () => {
  const [from, to] = [last, location.hash];
  if (from === to) return; // two quick steps back can report the same place twice
  last = to;
  render();
  $("content").focus({ preventScroll: true });
  scrollTo(0, !isMatch(to) && isMatch(from) ? seasonScroll : 0);
});
document.addEventListener("click", (e) => {
  if (!isMatch(location.hash)) seasonScroll = scrollY;
  const chip = e.target.closest("[data-show]");
  if (chip) {
    shown = chip.dataset.show;
    document.querySelectorAll("[data-show]").forEach((b) => b.setAttribute("aria-pressed", b === chip));
    $("matches").innerHTML = matches();
  }
  const button = e.target.closest("[data-panel]");
  if (button) openPanel(button);
});
function openPanel(button) {
  const article = button.closest("article");
  const panel = article.querySelector(".panel");
  const open = button.getAttribute("aria-expanded") !== "true";
  article.querySelectorAll("[data-panel]").forEach((b) => b.setAttribute("aria-expanded", open && b === button));
  panel.hidden = !open;
  const week = data.cases ? run.weeks[0] : run.weeks[location.hash.match(/\d+/)[0] - 1];
  panel.innerHTML = open ? panels[button.dataset.panel][2](week.steps[article.dataset.step]) : "";
  const edit = panel.querySelector(".book .add, .book .cut");
  if (edit) edit.parentElement.scrollTop = edit.offsetTop - edit.parentElement.offsetTop - 60;
}
// The arrow keys move between matches.
document.addEventListener("keydown", (e) => {
  if (!isMatch(location.hash) || e.metaKey || e.ctrlKey || e.altKey || e.target.closest(".scroll, pre")) return;
  document.querySelector({ ArrowLeft: ".bar [rel=prev]", ArrowRight: ".bar [rel=next]" }[e.key] || "none")?.click();
});

async function init() {
  const bytes = Uint8Array.from(atob("__BUNDLE__"), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  data = await new Response(stream).json();
  for (const [code, svg] of Object.entries(data.crests)) data.crests[code] = "data:image/svg+xml," + encodeURIComponent(svg);
  if (data.cases) {
    for (const c of data.cases) Object.assign(c, { label: c.summary.manager, manager: c.summary.manager, rules: ["strongest", "adaptive"].includes(c.summary.manager) });
    run = data.cases[0];
    club = "FUL";
  } else {
    run = data.run;
    club = run.settings.club;
    index(run.weeks);
  }
  last = location.hash;
  render();
}
init().catch((e) => {
  console.error(e);
  $("content").textContent = "Could not open this replay. Use a current browser with gzip decompression support.";
});
