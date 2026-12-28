const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const count = (n, noun) => `${n} ${noun}${n === 1 ? "" : "s"}`;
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
const surname = (name) => name.split(" ").at(-1);
const at = (d) => d.observation.minute || 0;
const live = (d) => d.observation.phase !== "prematch";
const clock = (minute) => (minute ? minute + "′" : "KO");

// What a decision changed. Kickoff plans are compared with the last kickoff plan.

const known = (d) => {
  const o = d.observation;
  const people = [...(o.squad || []), ...(o.market || []), ...(o.xi || []), ...(o.bench || []), ...(o.forced || [])];
  return new Map(people.map((p) => [String(p.id), p]));
};
const person = (people, id) => people.get(String(id)) || { name: String(id) };
function changed(d, before) {
  const a = d.action;
  const old = live(d) ? d.observation.plan : before?.action;
  const keys = Object.keys(tactics).filter((k) => a[k] != null && (!old || a[k] !== old[k]));
  return { old, keys, subs: a.subs || [], sign: a.sign, moved: live(d) && a.slots ? 1 : 0 };
}
function title(d, before) {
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
const isChange = (d, before) => {
  const c = changed(d, before);
  return Boolean(c.keys.length || c.subs.length || c.sign || c.moved);
};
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
      const before = live(d) ? undefined : kickoff;
      if (!live(d)) kickoff = d;
      return { k, w, d, before, visit: d.notebook, title: title(d, before), changed: isChange(d, before) };
    });
    const review = w.decisions.at(-1).review;
    if (review) w.steps.push({ k, w, visit: review, title: "Reviewed the match", review: true });
    w.steps.forEach((s, i) => Object.assign(s, { i, edited: edits(s.visit), rejected: s.review ? 0 : s.d.errors.length }));
    steps.push(...w.steps);
  });
}
const link = (s) => `#match-${s.k + 1}/${s.i + 1}`;
// Season

const filters = {
  all: ["All", () => true],
  lost: ["Lost", (w) => letter(w.game) === "L"],
  rejected: ["Rejected answers", (w) => w.steps.some((s) => s.rejected)],
  edited: ["Notebook edits", (w) => w.steps.some((s) => s.edited)],
};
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
      return `<a href="#match-${i + 1}/1" tabindex="-1" style="left:${x(i)}%;width:${100 / (n - 1)}%" aria-label="Match ${i + 1}"><span class="tip ${x(i) < 35 ? "left" : x(i) > 65 ? "right" : ""}">Match ${i + 1}, ${clubName(opponent(g))} ${score(g)}<br>${manager()} ${w.row.pts}${base ? `<br>Baseline manager ${base[i]}` : ""}</span></a>`;
    })
    .join("")}</div></section>`;
}
// One mark per decision, placed at its minute. The match page uses the same marks.
const mark = (s) => `<i class="mark ${s.rejected ? "rejected" : s.changed ? "changed" : ""} ${s.edited ? "edited" : ""}"></i>`;
function strip(w) {
  return `<div class="strip">${w.steps
    .filter((s) => !s.review || s.edited)
    .map((s) => {
      const left = s.review ? 100 : at(s.d);
      const when = s.review ? "Full time" : at(s.d) ? clock(at(s.d)) : "Kickoff";
      const text = [`${when}: ${esc(s.title)}`, badge(s)].filter(Boolean).join("<br>");
      return `<a href="${link(s)}" tabindex="-1" style="left:${left}%" aria-label="${when}, ${esc(s.title)}">${mark(s)}<span class="tip ${left > 50 ? "right" : "left"}">${text}</span></a>`;
    })
    .join("")}</div>`;
}
function matches() {
  return run.weeks
    .map((w, k) => {
      if (!filters[shown][1](w)) return "";
      const g = w.game;
      const result = letter(g);
      return `<div class="row"><span class="soft num">${k + 1}</span>${crest(opponent(g))}
      <a class="open" href="#match-${k + 1}/1">${clubName(opponent(g))} <span class="soft">${us(g) ? "away" : "home"}</span></a>
      <span class="result num"><b>${score(g)}</b><i class="${result}">${result}</i></span>${strip(w)}
      <span class="soft num table">${ordinal(w.row.rank)}, ${w.row.pts} pts</span></div>`;
    })
    .join("");
}
function seasonPage() {
  const chips = Object.entries(filters)
    .map(([key, [name, test]]) => {
      const n = run.weeks.filter(test).length;
      return n ? `<button data-show="${key}" aria-pressed="${shown === key}">${name} <span>${n}</span></button>` : "";
    })
    .join("");
  const any = (test) => steps.some(test);
  return `${seasonHero()}<div class="wrap">
  ${run.manager === "fake" ? '<p class="notice">This is a test run. Its thinking was written by fixed rules, not by an AI model.</p>' : ""}
  <div class="top">${chart()}${health()}</div>
  <section class="matches"><header><div><h2>Matches</h2><p class="soft">Each mark is a decision, placed at the minute it was made. Open a match to see the thinking behind it.</p></div>
  ${run.weeks.length > 1 ? `<div class="chips">${chips}</div>` : ""}</header>
  <p class="marks"><span><i class="mark changed"></i>Changed the plan</span><span><i class="mark"></i>Kept the plan</span>
  ${any((s) => s.rejected) ? '<span><i class="mark rejected"></i>Had an answer rejected</span>' : ""}${any((s) => s.edited) ? '<span><i class="mark edited"></i>Edited the notebook</span>' : ""}</p>
  <div class="row head"><span></span><span></span><span>Opponent</span><span>Result</span><span class="axis"><span>Kickoff</span><span>Half-time</span><span>Full time</span></span><span class="table">Table after</span></div>
  <div id="matches">${matches()}</div></section></div>`;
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
      return [{ minute: e.minute, code, kind: "goal", scorer: who, team: e.team, goal: true, text: `${who}, ${goals.join("–")}` }];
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
const badge = (s) =>
  [s.rejected && count(s.rejected, "rejected answer"), s.edited && "Edited the notebook"].filter(Boolean).join(", ");
function rail(w, open) {
  const all = [...moments(w)];
  let html = "";
  const flush = (minute) => {
    while (all.length && all[0].minute <= minute) {
      const e = all.shift();
      html += `<li class="event ${e.kind || ""}"><span class="num">${e.minute}′</span><i></i><span>${crest(e.code)}<span>${e.text}</span></span></li>`;
    }
  };
  for (const s of w.steps) {
    flush(s.review ? 90 : at(s.d));
    const current = s === open;
    html += `<li><a class="step ${s.changed || s.review ? "" : "kept"}" href="${link(s)}" ${current ? 'aria-current="step"' : ""}><span class="soft num">${s.review ? "FT" : clock(at(s.d))}</span>${mark(s)}<span>${esc(s.title)}</span>${badge(s) ? `<small class="soft">${badge(s)}</small>` : ""}</a></li>`;
    if (current) html += "<!--open-->";
  }
  flush(120);
  return html;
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
      const fit = p.fit == null ? "" : Math.round(p.fit);
      return `<div class="man ${fresh.has(String(p.id)) ? "moved" : fit !== "" && fit < 70 ? "tired" : ""}" style="left:${x}%;top:${y}%" title="${esc(p.name)}, ${fit}% fit"><b>${fit}</b><span>${esc(surname(p.name || String(p.id)))}</span></div>`;
    })
    .join("")}</div>`;
}
const span = ([from]) => (from <= 1 ? "kickoff" : from === 46 ? "half-time" : `${from - 1}′`);
function situation(s) {
  const o = s.d.observation;
  const g = s.w.game;
  if (!live(s.d)) {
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
  ${pitch(o.xi)}<p class="key">Numbers show fitness in percent. <span><i class="tired"></i>Under 70</span></p>`;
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
// Pair each reply with what it did: a notebook request, a rejection or the final action.
function thinking(s) {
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
  const silent = !replies.some((r) => r.reasoning);
  let missing = "";
  if (!s.review && silent)
    missing = replies.length ? "This model didn’t share its reasoning." : s.d.reason ? "" : "This run didn’t save the agent’s reasoning.";
  return `<section><h2>Thinking</h2>
  ${s.d?.reason ? `<p class="reason">${esc(s.d.reason)}</p>` : ""}
  ${parts.join("")}
  ${s.d?.note ? `<div class="thought"><p>${esc(s.d.note)}</p><p class="did">Note left for its next turn</p></div>` : ""}
  ${missing ? `<p class="soft">${missing}</p>` : ""}</section>`;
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
function book(s) {
  const [before, after] = [run.notebooks[s.visit.before], run.notebooks[s.visit.after]];
  const state = s.edited ? "edited here" : after ? "not changed here" : "empty";
  return `<section class="note"><h2>Notebook, ${state}</h2>${
    before || after
      ? `<div class="book scroll" tabindex="0">${diff(before, after)
          .map(([kind, text]) => `<div class="${kind}">${esc(text)}</div>`)
          .join("")}</div>`
      : ""
  }</section>`;
}
function change(s) {
  const d = s.d;
  const people = known(d);
  const c = changed(d, s.before);
  const name = (id) => esc(person(people, id).name);
  const fit = (id) => {
    const p = person(people, id);
    return p.fit == null ? "" : ` <span class="soft">${Math.round(p.fit)}%</span>`;
  };
  const items = [];
  if (c.sign) items.push(["Signing", `${name(c.sign)}, £${person(people, c.sign).fee}m`]);
  for (const k of live(d) || c.old ? c.keys : Object.keys(tactics)) {
    const [label, say] = tactics[k];
    if (d.action[k] == null) continue;
    items.push([label, `${say(d.action[k])}${c.old && c.old[k] != null ? ` <s>was ${say(c.old[k])[0].toLowerCase() + say(c.old[k]).slice(1)}</s>` : ""}`]);
  }
  for (const [off, on] of c.subs) items.push(["Substitution", `${name(on)}${fit(on)} on for ${name(off)}${fit(off)}`]);
  if (c.moved) items.push(["Positions", Object.entries(d.action.slots).filter(([, id]) => id).map(([slot, id]) => `${esc(slot)} ${name(id)}`).join(", ")]);
  const kept = live(d)
    ? "Kept the same plan and players."
    : `Same tactics as the last match: ${plan(d.action)}.`;
  let lineup = "";
  if (!live(d)) {
    const slots = Object.fromEntries(Object.entries(d.slots || {}).map(([slot, id]) => [id, slot]));
    const past = s.before && new Set(s.before.action.xi.map(String));
    const fresh = new Set(past ? d.action.xi.map(String).filter((id) => !past.has(id)) : []);
    lineup = `${pitch(d.action.xi.map((id) => ({ role: "M", ...person(people, id), id, slot: slots[id] })), fresh)}
    <p class="key">Numbers show fitness in percent. <i class="moved"></i>${past ? `New to the lineup: ${fresh.size}` : ""}</p>`;
    if (!past) lineup = lineup.replace('<i class="moved"></i>', "");
  }
  return {
    text: `<section class="change"><h2>Change</h2>${items.length ? `<ul class="changes">${items.map(([k, v]) => `<li><span class="soft">${k}</span><span>${v}</span></li>`).join("")}</ul>` : `<p>${kept}</p>`}</section>`,
    lineup,
  };
}
function until(s) {
  const g = s.w.game;
  const from = at(s.d);
  const next = s.w.steps[s.i + 1];
  const to = next && !next.review ? at(next.d) : 120;
  const within = (e) => e.minute > from && e.minute <= to;
  const shots = [0, 1].map((t) => g.events.filter((e) => within(e) && e.kind === "shot" && e.team === t).length);
  const mine = us(g);
  const seen = moments(s.w).filter(within);
  const final = to === 120;
  return `<section><h2>${final ? "Until full time" : `Until the next decision, ${clock(to)}`}</h2>
  <p>Shots ${shots[mine]}–${shots[1 - mine]}${seen.some((e) => e.goal) ? "" : ", no goals"}.${final ? ` Finished ${score(g)}.` : ""}</p>
  ${seen.length ? `<ul class="then">${seen.map((e) => `<li><span class="soft num">${e.minute}′</span>${crest(e.code)}<span>${e.text}</span></li>`).join("")}</ul>` : ""}</section>`;
}
const raw = (name, value) =>
  `<details><summary>${name}</summary><pre>${esc(typeof value === "string" ? value : JSON.stringify(value, null, 2))}</pre></details>`;
function exact(s) {
  const replies = s.visit?.replies || [];
  const looked = (s.visit?.events || []).filter((e) => ["report", "read", "search"].includes(e.request?.op));
  return `<section class="raw">${s.review ? "" : raw("Exact input", s.d.observation)}
  ${replies.length ? raw("Raw answers", replies.map((r) => r.answer).join("\n\n")) : s.review ? "" : raw("Action", s.d.action)}
  ${looked.length ? raw("What it looked up", looked.map((e) => e.result)) : ""}</section>`;
}
function walk(s) {
  const all = data.cases ? s.w.steps : steps;
  const i = all.indexOf(s);
  const go = (n, text) => (all[n] ? `<a href="${data.cases ? "#case-" + (data.cases.indexOf(run) + 1) + "/" + (n + 1) : link(all[n])}">${text}</a>` : `<span>${text}</span>`);
  return all.length > 1 ? `<div class="walk">${go(i - 1, "Previous")}${go(i + 1, "Next")}</div>` : "";
}
function detail(s) {
  const heading = `<header><div><p class="soft">${s.review ? "Full time" : at(s.d) ? `${at(s.d)} minutes` : "Before kickoff"}</p><h1>${esc(s.title)}</h1></div>${walk(s)}</header>`;
  let body;
  if (s.review) body = `<div class="stack">${thinking(s)}${book(s)}${exact(s)}</div>`;
  else {
    const c = change(s);
    const delegated = s.d.source === "adaptive" && run.manager !== "adaptive";
    const why = run.rules
      ? `<section><h2>Thinking</h2><p class="soft">None. ${manager()} follows fixed rules.</p></section>`
      : delegated
        ? '<section><h2>Thinking</h2><p class="soft">None. In this run the agent only decides before kickoff.</p></section>'
        : thinking(s) + (s.visit ? book(s) : "");
    body = `<div class="panes"><section><h2>Situation</h2>${situation(s)}</section>
    <div class="stack">${why}${c.text}${c.lineup ? `<section><h2>Lineup</h2>${c.lineup}</section>` : ""}${until(s)}${exact(s)}</div></div>`;
  }
  return `<article class="detail">${heading}${body}<div class="foot">${walk(s)}</div></article>`;
}
function versus(w) {
  const g = w.game;
  const goals = [{}, {}];
  for (const e of moments(w)) if (e.goal) (goals[e.team][e.scorer] ||= []).push(e.minute + "′");
  const scorers = (team) => Object.entries(goals[team]).map(([name, minutes]) => `${surname(name)} ${minutes.join(", ")}`).join("<br>");
  const side = (code, team) => `<div>${crest(code)}<p><b>${clubName(code)}</b><span>${scorers(team)}</span></p></div>`;
  return `<div class="versus">${side(g.home, 0)}<strong>${g.score.join("–")}</strong>${side(g.away, 1)}</div>`;
}
function tracePage(w, i, bar) {
  const open = w.steps[Math.min(Math.max(i, 0), w.steps.length - 1)];
  const [before, after] = rail(w, open).split("<!--open-->");
  // On a phone the open decision sits inside the list. On a wide screen it sits beside it.
  const narrow = matchMedia("(max-width: 760px)").matches;
  return `<header class="hero slim"><div class="wrap"><nav class="bar">${bar}</nav>${versus(w)}</div></header><div class="wrap trace">${
    narrow
      ? `<ol>${before}</ol>${detail(open)}<ol>${after}</ol>`
      : `<ol class="steps">${before}${after}</ol>${detail(open)}`
  }</div>`;
}

// Saved match situations

function casesPage() {
  const n = data.cases[0].summary.rows.length;
  return `<header class="hero"><div class="wrap"><h1>Three match situations</h1><p class="versus-base">${manager()} makes one decision mid-match. Each match is then finished ${n} times with that decision and ${n} times without it.</p></div></header><div class="wrap cases">
  <div class="row case head"><span></span><span></span><span>Average points</span><span>With</span><span>Without</span></div>
  <div class="rows">${data.cases
    .map((c, i) => {
      const [a, b] = c.summary.means.points;
      return `<a class="row case" href="#case-${i + 1}/1"><span class="soft">${i + 1}</span>${crest("FUL")}<span>${cases[c.name]}</span><b class="num">${a.toFixed(2)}</b><span class="soft num">${b.toFixed(2)}</span></a>`;
    })
    .join("")}</div></div>`;
}

function render() {
  const [, kind, number, step = 1] = location.hash.match(/^#(match|case)-(\d+)(?:\/(\d+))?$/) || [];
  const k = number - 1;
  let html;
  if (data.cases) {
    const c = kind && data.cases[k];
    if (c) {
      run = c;
      index(c.weeks);
      html = tracePage(c.weeks[0], step - 1, `<a href="#">← All situations</a><span>${cases[c.name]}. One of ${c.summary.rows.length} finishes.</span>`);
    } else html = casesPage();
  } else if (kind === "match" && run.weeks[k]) {
    const go = (i, text) => (run.weeks[i] ? `<a href="#match-${i + 1}/1">${text}</a>` : "");
    html = tracePage(
      run.weeks[k],
      step - 1,
      `<a href="#season">← Season</a><span class="end">Match ${k + 1} of ${run.weeks.length}</span>${go(k - 1, 'Previous<span class="wide"> match</span>')}${go(k + 1, 'Next<span class="wide"> match</span>')}`,
    );
  } else html = seasonPage();
  document.documentElement.style.setProperty("--club", colors[club] || "#1d3a6e");
  $("content").innerHTML = html;
  const edit = document.querySelector(".book .add, .book .cut");
  if (edit) edit.parentElement.scrollTop = edit.offsetTop - edit.parentElement.offsetTop - 60;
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
  if (!isMatch(to)) scrollTo(0, isMatch(from) ? seasonScroll : 0);
  else if (from.split("/")[0] !== to.split("/")[0]) scrollTo(0, 0);
  else {
    const open = document.querySelector(".step[aria-current]");
    if (matchMedia("(max-width: 760px)").matches) open.scrollIntoView({ block: "start" });
    else if (document.querySelector(".trace").getBoundingClientRect().top < 0) document.querySelector(".trace").scrollIntoView();
  }
});
document.addEventListener("click", (e) => {
  if (!isMatch(location.hash)) seasonScroll = scrollY;
  const chip = e.target.closest("[data-show]");
  if (!chip) return;
  shown = chip.dataset.show;
  document.querySelectorAll("[data-show]").forEach((b) => b.setAttribute("aria-pressed", b === chip));
  $("matches").innerHTML = matches();
});
// The arrow keys step through decisions.
document.addEventListener("keydown", (e) => {
  if (!isMatch(location.hash) || e.metaKey || e.ctrlKey || e.altKey || e.target.closest(".scroll, pre")) return;
  const links = document.querySelector(".detail > header .walk")?.children;
  const target = links && { ArrowLeft: links[0], ArrowRight: links[1] }[e.key];
  if (target?.href) location.hash = target.hash;
});
matchMedia("(max-width: 760px)").addEventListener("change", render);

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
