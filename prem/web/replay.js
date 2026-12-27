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
let search = { text: "", only: "all" };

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
const written = (s) =>
  [
    s.d?.reason,
    ...(s.visit?.replies || []).map((r) => r.reasoning),
    s.d?.note,
    ...(s.visit?.events || []).map((e) => e.request?.text),
  ].filter((t) => typeof t === "string" && t);

// Season

const filters = {
  all: ["All matches", () => true],
  changed: ["Changed the plan", (s) => s.changed],
  rejected: ["Rejected answers", (s) => s.rejected],
  edited: ["Notebook edits", (s) => s.edited],
};
function health() {
  const r = run.result;
  const models = [...new Set(steps.flatMap((s) => (s.visit?.replies || []).map((x) => x.model)).filter(Boolean))];
  const facts = [
    [run.rules ? "Manager" : "Model", manager()],
    models.length && models.join() !== run.label && ["Answered by", esc(models.join(", "))],
    run.started && ["Run on", new Date(run.started).toLocaleDateString("en-US", { dateStyle: "medium" })],
    ["Decisions", r.decisions],
    !run.rules && ["Rejected answers", r.invalid ?? 0],
    !run.rules && r.calls != null && ["Model calls", r.calls],
    !run.rules && ["Cost", r.cost == null ? "Not reported" : "$" + r.cost.toFixed(2)],
    ["Setup", `${run.settings.roster === "2026-27" ? "2026/27 squads" : "Simulated players"}, seed ${run.settings.seed}`],
  ];
  return `<dl class="facts">${facts
    .filter(Boolean)
    .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("")}</dl>`;
}
function result() {
  const row = run.weeks.at(-1).row;
  const place = `${ordinal(row.rank)} with ${count(row.pts, "point")}`;
  if (!data.baseline) return `<h2>Result</h2><p class="score">${row.pts}</p><p>Finished ${place}. There is no baseline season to compare it with.</p>`;
  const base = data.baseline.at(-1);
  const gap = row.pts - base.pts;
  const scored = data.pair.delta != null;
  const compare = `Finished ${place}. The baseline manager got ${base.pts}.`;
  const average = data.n > 1 && data.mean != null ? ` Average over ${data.n} seasons: ${signed(data.mean)}.` : "";
  return `<h2>${scored ? "Score" : "Not scored"}</h2><p class="score">${signed(gap)}</p><p>${compare}${average}</p>
  ${scored ? "" : `<p class="soft">${esc(data.pair.exclusion || "Only full 38-match seasons count.")}</p>`}`;
}
function chart() {
  const n = run.weeks.length;
  if (n < 3) return "";
  const series = [run.weeks.map((w) => w.row.pts), ...(data.baseline ? [data.baseline.map((r) => r.pts)] : [])];
  const step = Math.max(...series.flat()) > 60 ? 25 : 10;
  const max = Math.ceil(Math.max(...series.flat(), step) / step) * step;
  const x = (i) => (100 * i) / (n - 1);
  const y = (v) => 100 - (100 * v) / max;
  const line = (points, i) =>
    `<polyline points="${points.map((v, j) => `${x(j)},${y(v)}`).join(" ")}" fill="none" stroke="${i ? "#8b94a1" : "#2456d6"}" stroke-width="2" ${i ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
  const ticks = [0, 1, 2, 3, 4].map((q) => Math.round((q * (n - 1)) / 4));
  return `<section><h2>Points after each match</h2>
  <div class="legend"><span><i></i>${manager()}</span>${data.baseline ? '<span><i class="base"></i>Baseline manager</span>' : ""}</div>
  <div class="chart">
  ${Array.from({ length: max / step + 1 }, (_, i) => `<div class="grid" style="top:${y(i * step)}%"><span>${i * step}</span></div>`).join("")}
  ${[...new Set(ticks)].map((i) => `<span class="tick" style="left:${x(i)}%">${i ? i + 1 : "Match 1"}</span>`).join("")}
  <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${series.map(line).reverse().join("")}</svg>
  ${run.weeks
    .map((w, i) => {
      const g = w.game;
      const base = data.baseline?.[i].pts;
      return `<a href="#match-${i + 1}/1" tabindex="-1" style="left:${x(i)}%;width:${100 / (n - 1)}%" aria-label="Match ${i + 1}"><span class="tip ${x(i) < 35 ? "left" : x(i) > 65 ? "right" : ""}">Match ${i + 1}, ${clubName(opponent(g))} ${score(g)}<br>${manager()} ${w.row.pts}${base == null ? "" : `<br>Baseline manager ${base}`}</span></a>`;
    })
    .join("")}</div></section>`;
}
// Season rows name only the opponent, so the managed club's goals come first.
const score = (g) => (us(g) ? [...g.score].reverse() : g.score).join("–");
const letter = (g) => {
  const gap = g.score[us(g)] - g.score[1 - us(g)];
  return gap > 0 ? "W" : gap < 0 ? "L" : "D";
};
function matches() {
  return `<div class="row head"><span></span><span></span><span>Match</span><span>Result</span><span>Changes</span><span>Rejected</span></div>
  <div class="rows">${run.weeks
    .map((w, k) => {
      const g = w.game;
      const changes = w.steps.filter((s) => s.changed && live(s.d)).length;
      const rejected = w.steps.reduce((sum, s) => sum + s.rejected, 0);
      return `<a class="row" href="#match-${k + 1}/1"><span class="soft num">${k + 1}</span>${crest(opponent(g))}
      <span>${clubName(opponent(g))}${us(g) ? ' <span class="soft">away</span>' : ""}</span>
      <span class="result num"><span class="soft">${letter(g)}</span><b>${score(g)}</b></span>
      <span class="${changes ? "" : "soft"}">${changes ? count(changes, "change") : "None"}</span><span>${rejected || ""}</span></a>`;
    })
    .join("")}</div>`;
}
function excerpt(text, term) {
  const i = text.toLowerCase().indexOf(term);
  const from = i < 60 ? 0 : text.lastIndexOf(" ", i - 50) + 1;
  const to = i + term.length + 110;
  return `${from ? "…" : ""}${esc(text.slice(from, i))}<mark>${esc(text.slice(i, i + term.length))}</mark>${esc(text.slice(i + term.length, to))}${to < text.length ? "…" : ""}`;
}
function hits() {
  const term = search.text.trim().toLowerCase();
  const found = steps.filter(filters[search.only][1]).flatMap((s) => {
    if (!term) return [[s, s.d?.reason ? esc(s.d.reason) : ""]];
    const text = written(s).find((t) => t.toLowerCase().includes(term));
    return text ? [[s, excerpt(text, term)]] : [];
  });
  if (!found.length) return '<p class="empty">No decisions match.</p>';
  return `<p class="soft" style="padding:0 0 10px">${count(found.length, "decision")}</p><div class="rows">${found
    .map(
      ([s, text]) => `<a class="hit" href="${link(s)}">${crest(opponent(s.w.game))}<span><b>${esc(s.title)}</b>
    <span class="soft">Match ${s.k + 1}, ${clubName(opponent(s.w.game))}, ${s.review ? "full time" : at(s.d) ? clock(at(s.d)) : "kickoff"}</span></span>${text ? `<p>${text}</p>` : ""}</a>`,
    )
    .join("")}</div>`;
}
const results = () => (search.text.trim() || search.only !== "all" ? hits() : matches());
function seasonPage() {
  const chips = Object.entries(filters)
    .map(([key, [name, test]]) => {
      const n = steps.filter(test).length;
      if (!n) return "";
      return `<button class="chip" data-only="${key}" aria-pressed="${search.only === key}">${name}${key === "all" ? "" : " " + n}</button>`;
    })
    .join("");
  return `<header class="club">${crest(club)}<div><h1>${clubName(club)}</h1><p class="soft">Managed by ${manager()} for ${run.weeks.length === 1 ? "one simulated match" : `${run.weeks.length} simulated matches`}</p></div></header>
  ${run.manager === "fake" ? '<p class="notice">This is a test run. Its thinking was written by fixed rules, not by an AI model.</p>' : ""}
  <div class="top"><section>${result()}${health()}</section>${chart()}</div>
  <div class="find">${steps.some((s) => written(s).length) ? `<input type="search" id="search" placeholder="Search what the agent wrote" aria-label="Search what the agent wrote" value="${esc(search.text)}">` : ""}${chips}</div>
  <div id="results">${results()}</div>`;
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
      return [{ minute: e.minute, code, goal: true, text: `${who}, ${goals.join("–")}` }];
    }
    if (e.kind === "red") return [{ minute: e.minute, code, text: `${who} sent off${e.second ? " (second yellow)" : ""}` }];
    if (e.kind === "yellow") return [{ minute: e.minute, code, text: `${who} booked` }];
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
      html += `<li class="event ${e.goal ? "goal" : ""}"><span class="num">${e.minute}′</span><span>${crest(e.code)}<span>${e.text}</span></span></li>`;
    }
  };
  for (const s of w.steps) {
    flush(s.review ? 90 : at(s.d));
    const current = s === open;
    html += `<li><a class="step ${s.changed || s.review ? "" : "kept"}" href="${link(s)}" ${current ? 'aria-current="step"' : ""}><span class="soft num">${s.review ? "FT" : clock(at(s.d))}</span><span>${esc(s.title)}</span>${badge(s) ? `<small class="soft">${badge(s)}</small>` : ""}</a></li>`;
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
  ${pitch(o.xi)}<p class="key">Numbers show fitness in percent. <i style="background:#ffe3b8"></i>Under 70</p>`;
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
  return `<section><h2>Notebook, ${state}</h2>${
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
    <p class="key">Numbers show fitness in percent. <i style="background:var(--ink)"></i>${past ? `New to the lineup: ${fresh.size}` : ""}</p>`;
    if (!past) lineup = lineup.replace('<i style="background:var(--ink)"></i>', "");
  }
  return {
    text: `<section><h2>Change</h2>${items.length ? `<ul class="changes">${items.map(([k, v]) => `<li><span class="soft">${k}</span><span>${v}</span></li>`).join("")}</ul>` : `<p>${kept}</p>`}</section>`,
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
  return `<section>${s.review ? "" : raw("Exact input", s.d.observation)}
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
function versus(g) {
  return `<header class="versus"><div>${crest(g.home)}<span>${clubName(g.home)}</span></div><strong>${g.score.join("–")}</strong><div>${crest(g.away)}<span>${clubName(g.away)}</span></div></header>`;
}
function tracePage(w, i, bar) {
  const open = w.steps[Math.min(Math.max(i, 0), w.steps.length - 1)];
  const [before, after] = rail(w, open).split("<!--open-->");
  // On a phone the open decision sits inside the list. On a wide screen it sits beside it.
  const narrow = matchMedia("(max-width: 760px)").matches;
  return `<nav class="bar">${bar}</nav>${versus(w.game)}<div class="trace">${
    narrow
      ? `<ol>${before}</ol>${detail(open)}<ol>${after}</ol>`
      : `<ol class="steps">${before}${after}</ol>${detail(open)}`
  }</div>`;
}

// Saved match situations

function casesPage() {
  const n = data.cases[0].summary.rows.length;
  return `<h1>Three match situations</h1><p style="margin:10px 0 28px;max-width:620px">${manager()} makes one decision mid-match. Each match is then finished ${n} times with that decision and ${n} times without it.</p>
  <div class="row case head"><span></span><span></span><span>Average points</span><span>With</span><span>Without</span></div>
  <div class="rows">${data.cases
    .map((c, i) => {
      const [a, b] = c.summary.means.points;
      return `<a class="row case" href="#case-${i + 1}/1"><span class="soft">${i + 1}</span>${crest("FUL")}<span>${cases[c.name]}</span><b class="num">${a.toFixed(2)}</b><span class="soft num">${b.toFixed(2)}</span></a>`;
    })
    .join("")}</div>`;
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
      html = tracePage(c.weeks[0], step - 1, `<a href="#">← All situations</a><span class="soft">${cases[c.name]}. One of ${c.summary.rows.length} finishes.</span>`);
    } else html = casesPage();
  } else if (kind === "match" && run.weeks[k]) {
    const go = (i, text) => (run.weeks[i] ? `<a href="#match-${i + 1}/1">${text}</a>` : "");
    html = tracePage(
      run.weeks[k],
      step - 1,
      `<a href="#season">← Season</a><span class="soft end">Match ${k + 1} of ${run.weeks.length}</span>${go(k - 1, 'Previous<span class="wide"> match</span>')}${go(k + 1, 'Next<span class="wide"> match</span>')}`,
    );
  } else html = seasonPage();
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
  const chip = e.target.closest("[data-only]");
  if (!chip) return;
  search.only = chip.dataset.only;
  document.querySelectorAll("[data-only]").forEach((b) => b.setAttribute("aria-pressed", b === chip));
  $("results").innerHTML = results();
});
document.addEventListener("input", (e) => {
  if (e.target.id !== "search") return;
  search.text = e.target.value;
  $("results").innerHTML = results();
});
// The arrow keys step through decisions.
document.addEventListener("keydown", (e) => {
  if (!isMatch(location.hash) || e.metaKey || e.ctrlKey || e.altKey || e.target.closest(".scroll, pre, input")) return;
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
