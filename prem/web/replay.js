const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

// Scripted managers. Any other label is the name of a model.
const scripts = {
  strongest: ["Strongest XI", "a script that always picks the highest-rated available team"],
  adaptive: ["Baseline coach", "the scripted manager every model is measured against"],
  hold: ["No change", "the plan already in place"],
  human: ["Human", "a person making every decision"],
  fake: ["Test manager", "a stand-in used to check the simulator"],
};
const cases = {
  protect: "Protect a lead",
  press: "Beat the press",
  chase: "Chase an equalizer",
};

let data,
  runs,
  club,
  shown = 0,
  crests = {};

const script = (r) => (Object.hasOwn(scripts, r.label) ? scripts[r.label] : null);
const label = (r) => esc(script(r)?.[0] ?? r.label);
const about = (r) => script(r)?.[1] ?? "an AI model";
const clubName = (code) => esc(data.clubs[code] || code);
const crest = (code) =>
  `<span class="crest">${crests[code] ? `<img src="${crests[code]}" alt="">` : esc(code)}</span>`;
const plural = (n, noun) => `${n} ${noun}${n === 1 ? "" : "s"}`;
const ordinal = (n) =>
  n + ((!(n > 10 && n < 14) && { 1: "st", 2: "nd", 3: "rd" }[n % 10]) || "th");
const capital = (s) => s[0].toUpperCase() + s.slice(1);
const each = (fn) => runs.map(fn).join("");
const weeks = () => runs[0].weeks;
const managed = (w) => w.games[0];
const team = (g) => (g.home === club ? 0 : 1);
const player = (g, id) => esc(g.starting[0].names?.[id] || g.starting[1].names?.[id] || id);
const clock = (minute) => (minute ? minute + "′" : "KO");
const at = (d) => d.observation.minute || 0;
const outcome = (g) => {
  const gap = g.score[team(g)] - g.score[1 - team(g)];
  return gap > 0 ? "W" : gap < 0 ? "L" : "D";
};

// Season

function summary() {
  const [us, them] = runs.map((r) => r.weeks.at(-1).row);
  const n = weeks().length;
  const result = `${label(runs[0])} ${n === 38 ? "finished" : "was"} ${ordinal(us.rank)} with ${plural(us.pts, "point")}`;
  if (!them) return `${result}.`;
  const gap = us.pts - them.pts;
  const compared = gap
    ? `${Math.abs(gap)} ${gap > 0 ? "more" : "fewer"} than the baseline coach`
    : "level with the baseline coach";
  if (data.pair.delta != null) return `${result}, ${compared}.`;
  return `${result}. This run isn’t scored. <span class="quiet">${esc(data.pair.exclusion || "Only full 38-match seasons are.")}</span>`;
}
function matches() {
  // Scores here put the managed club first, since each row names only the opponent.
  return `<div class="head"><span></span><span></span><span></span>${each((r) => `<span>${label(r)}</span>`)}</div>
  ${weeks()
    .map((w, i) => {
      const g = managed(w),
        away = team(g);
      return `<a class="row" href="#match-${i + 1}"><span>${i + 1}</span>${crest(away ? g.home : g.away)}
      <span>${clubName(away ? g.home : g.away)}${away ? ' <span class="quiet">away</span>' : ""}</span>
      ${each((r, j) => {
        const game = managed(r.weeks[i]),
          o = outcome(game);
        const score = away ? [...game.score].reverse() : game.score;
        return `<span class="${j ? "quiet" : o}"><span class="score"><i>${o}</i>${score.join("–")}</span></span>`;
      })}</a>`;
    })
    .join("")}`;
}
function standings() {
  return `<div class="head table"><span></span><span></span><span></span><span class="wide">W</span><span class="wide">D</span><span class="wide">L</span><span>GD</span><span>Pts</span></div>
  ${runs[0].weeks
    .at(-1)
    .table.map(
      (t) => `<div class="row table ${t.club === club ? "here" : ""}"><span>${t.rank}</span>${crest(t.club)}<span>${clubName(t.club)}</span>
    <span class="wide">${t.w}</span><span class="wide">${t.d}</span><span class="wide">${t.l}</span><span>${t.gd > 0 ? "+" : t.gd < 0 ? "−" : ""}${Math.abs(t.gd)}</span><span>${t.pts}</span></div>`,
    )
    .join("")}`;
}
function footer() {
  const s = runs[0].settings;
  const setup = s
    ? ` ${s.roster === "2026-27" ? "2026/27 squads" : "Made-up players"}, seed ${s.seed}.`
    : "";
  const same = runs.length > 1 && s ? " Both get the same club, squad and fixtures." : "";
  const average = data.n > 1 && data.mean != null ? ` Average gap over ${data.n} seasons: ${data.mean}.` : "";
  return `<footer>${runs.map((r) => `${label(r)} is ${about(r)}.`).join(" ")}${same} All results are simulated.${setup}${average}</footer>`;
}
function seasonPage(tab) {
  return `<header class="club">${crest(club)}<h1>${clubName(club)}</h1></header>
  <p class="lead">${summary()}</p>
  <nav class="tabs"><a href="#matches" ${tab === "table" ? "" : 'aria-current="page"'}>Matches</a><a href="#table" ${tab === "table" ? 'aria-current="page"' : ""}>Table</a></nav>
  <section class="${runs.length > 1 ? "" : "single"}">${tab === "table" ? standings() : matches()}</section>${footer()}`;
}

// Match

const words = {
  press: { high: "high press", balanced: "balanced press", low: "low press" },
  route: { wide: "attack down the wings", central: "play through the middle", direct: "play direct" },
  cover: { left: "protect the left", right: "protect the right", center: "protect the middle", balanced: "cover both sides" },
};
// One sentence per decision, or nothing when the manager kept the plan.
function plan(p, g) {
  const live = "stop" in p;
  const tactics = [
    p.formation,
    words.press[p.press],
    words.route[p.route],
    (live || p.cover !== "balanced") && words.cover[p.cover],
    live && p.outlet != null && (p.outlet ? "keep a forward up" : "bring the forward back"),
    live && p.slots && "change positions",
  ];
  const parts = [
    p.sign && `sign ${player(g, p.sign)}`,
    tactics.filter(Boolean).join(", "),
    ...(p.subs || []).map(([off, on]) => `${player(g, on)} on for ${player(g, off)}`),
  ];
  return parts.filter(Boolean).map((s) => capital(s) + ".").join(" ");
}
function timeline(w) {
  const g = managed(w),
    score = [0, 0],
    list = [];
  const add = (minute, order, text, end = "") => list.push({ minute, order, text, end });
  for (const e of g.events) {
    const code = e.team ? g.away : g.home;
    if (e.outcome === "goal") {
      score[e.team]++;
      add(e.minute, 1, `<span class="goal">${crest(code)}${player(g, e.player)}</span>`, `<b>${score.join("–")}</b>`);
    } else if (e.kind === "red")
      add(e.minute, 1, `<span class="goal">${crest(code)}${player(g, e.player)} sent off</span>`);
    else if (e.kind === "emergency" && code === club && e.subs?.length)
      add(e.minute, 2, plan({ subs: e.subs }, g));
  }
  for (const d of w.decisions) {
    const text = plan(d.action, g);
    const note = d.note ? `<p class="note">${esc(d.note)}</p>` : "";
    if (text || note) add(at(d), at(d) ? 2 : 0, (text || "No change.") + note);
  }
  return list
    .sort((a, b) => a.minute - b.minute || a.order - b.order)
    .map((e) => `<div class="event"><span>${clock(e.minute)}</span><div>${e.text}</div>${e.end}</div>`)
    .join("");
}
const raw = (title, value) =>
  `<details><summary>${title}</summary><pre>${esc(JSON.stringify(value, null, 2))}</pre></details>`;
function records(w) {
  const g = managed(w);
  const lineups = g.starting
    .map(
      (s, t) => `<h3>${clubName(t ? g.away : g.home)}, ${esc(s.plan.formation)}</h3>
    <p>${s.xi.map((id) => player(g, id)).join(", ")}</p><p class="quiet">Bench: ${s.bench.map((id) => player(g, id)).join(", ") || "none"}</p>`,
    )
    .join("");
  const decisions = w.decisions
    .map(
      (d) => `<h3>${clock(at(d))}</h3><p>${plan(d.action, g) || "No change."}</p>
    ${d.fallback ? "<p>Scripted fallback used.</p>" : ""}
    ${raw("What the manager saw", d.observation)}
    ${raw("Its answer", { action: d.numbered_action ?? d.action, errors: d.errors, note: d.note })}
    ${d.notebook?.length ? raw("Notebook before this decision", d.notebook) : ""}
    ${d.reflection?.length ? raw("Notebook after full time", d.reflection) : ""}`,
    )
    .join("");
  return `<details><summary>Lineups</summary><div>${lineups}</div></details>
  <details><summary>Every decision in full</summary><div>${decisions}</div></details>`;
}
function game(k) {
  const w = runs[shown].weeks[k],
    g = managed(w);
  const side = (code) => `<div>${crest(code)}<div>${clubName(code)}</div></div>`;
  const choose = (r, i) =>
    `<button data-run="${i}" aria-pressed="${i === shown}">${label(r)}</button>`;
  return `<div class="match">${side(g.home)}<strong>${g.score.join("–")}</strong>${side(g.away)}</div>
  ${runs.length > 1 ? `<div class="tabs runs">${each(choose)}</div>` : ""}
  <div class="events">${timeline(w)}${records(w)}</div>`;
}
function matchPage(k) {
  const step = (i, text) => (weeks()[i] ? `<a href="#match-${i + 1}">${text}</a>` : "");
  return `<nav class="tabs" style="margin-top:0"><a href="#matches">← ${clubName(club)}</a><span class="end">Match ${k + 1}</span>${step(k - 1, "Previous")}${step(k + 1, "Next")}</nav>${game(k)}`;
}

// Saved match situations

function casesPage() {
  return `<h1>Three match situations</h1>
  <p class="lead">${label(runs[0])} makes one decision mid-match. Each match is then finished ${data.cases[0].summary.rows.length} times, with and without it.</p>
  <div class="head"><span></span><span></span><span>Average points</span>${each((r) => `<span>${label(r)}</span>`)}</div>
  ${data.cases
    .map((c, i) => {
      const [a, b] = c.summary.means.points;
      return `<a class="row" href="#case-${i + 1}"><span>${i + 1}</span>${crest("FUL")}<span>${cases[c.name]}</span><span class="W">${a.toFixed(2)}</span><span class="quiet">${b.toFixed(2)}</span></a>`;
    })
    .join("")}${footer()}`;
}
function casePage(c) {
  const d = runs[0].weeks[0].decisions[0],
    o = d.observation;
  const state = o.score[0] === o.score[1] ? "level" : o.score[0] > o.score[1] ? "leading" : "trailing";
  return `<nav class="tabs" style="margin-top:0"><a href="#matches">← All situations</a></nav><br>
  <h1>${cases[c.name]}</h1><p class="lead">Fulham are ${state} ${o.score.join("–")} after ${at(d)} minutes${o.counts[0] < 11 ? ` with ${o.counts[0]} players` : ""}. This is one of the ${c.summary.rows.length} finishes.</p>${game(0)}`;
}

function render() {
  const [, kind, number] = location.hash.match(/^#(match|case)-(\d+)$/) || [];
  const i = number - 1;
  let body;
  if (data.cases) {
    const c = kind === "case" && data.cases[i];
    runs = (c || data.cases[0]).runs;
    body = c ? casePage(c) : casesPage();
  } else if (kind === "match" && weeks()[i]) body = matchPage(i);
  else body = seasonPage(location.hash.slice(1));
  $("content").innerHTML = body;
}
let last = "",
  lastScroll = 0,
  returnTo = 0;
addEventListener("hashchange", () => {
  const list = (hash) => !/-\d/.test(hash);
  // Coming back from a match returns to the same place in the list.
  if (list(last) && !list(location.hash)) returnTo = lastScroll;
  const back = !list(last) && list(location.hash);
  const switched = list(last) && list(location.hash);
  if (list(location.hash)) shown = 0;
  last = location.hash;
  render();
  $("content").focus({ preventScroll: true });
  if (!switched) scrollTo(0, back ? returnTo : 0);
});
document.addEventListener("click", (e) => {
  lastScroll = scrollY;
  const button = e.target.closest("[data-run]");
  if (!button) return;
  shown = +button.dataset.run;
  render();
  document.querySelector(`[data-run="${shown}"]`).focus();
});

async function init() {
  const bytes = Uint8Array.from(atob("__BUNDLE__"), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  data = await new Response(stream).json();
  for (const [code, svg] of Object.entries(data.crests))
    crests[code] = "data:image/svg+xml," + encodeURIComponent(svg);
  runs = data.runs ?? data.cases[0].runs;
  club = runs[0].settings?.club ?? "FUL";
  last = location.hash;
  render();
}
init().catch((e) => {
  console.error(e);
  $("content").textContent =
    "Could not open this replay. Use a current browser with gzip decompression support.";
});
