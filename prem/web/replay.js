const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

// Scripted managers. Any other label is the name of a model.
const scripts = {
  strongest: [
    "Strongest XI",
    "A simple script. It plays the highest-rated available team in a 4-4-2, never changes the plan and makes no transfers.",
  ],
  adaptive: [
    "Baseline coach",
    "The scripted manager every model is measured against. It weighs fitness, form and the opponent, and can sign players, change tactics and make substitutions.",
  ],
  hold: ["No changes", "Keeps the plan it already had until full time."],
  human: ["Human", "A person made every decision."],
  fake: ["Test manager", "A stand-in used to check that the simulator works."],
};
const cases = {
  protect: ["Protect a lead", "Attacks into Fulham’s box", "entries_against"],
  press: ["Beat the press", "Balls lost near Fulham’s goal", "own_third_losses"],
  chase: ["Chase an equalizer", "Fulham shots", "shots"],
};
const SEASON = 300,
  LIST = 339,
  TABLE = 340,
  SQUAD = 341,
  HELP = 100,
  CASES = 201;
const views = { story: "Story", decisions: "Decisions in detail", lineups: "Lineups", events: "All events" };

let data,
  runs,
  club,
  page = SEASON,
  view = "story",
  moment = 90,
  tableWeek;

const script = (r) => (Object.hasOwn(scripts, r.label) ? scripts[r.label] : null);
const label = (r) => esc(script(r)?.[0] ?? r.label);
const about = (r) =>
  script(r)?.[1] ??
  "An AI model. It picks the team and tactics before each match, and can change them during play when the run allows it.";
const name = (r, i, text = label(r)) => `<span class="name run-${i}">${text}</span>`;
const clubName = (code) => esc(data.clubs[code] || code);
const fixture = (g) => clubName(g.home) + " v " + clubName(g.away);
const ordinal = (n) => {
  const teen = n % 100 > 10 && n % 100 < 14;
  return n + ((!teen && { 1: "st", 2: "nd", 3: "rd" }[n % 10]) || "th");
};
const count = (n, noun, many = noun + "s") => `${n} ${Math.abs(n) === 1 ? noun : many}`;
const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
const time = (t) => (t === 0 ? "KO" : t === 90 ? "FT" : t + "'");
const each = (fn) => runs.map(fn).join("");
const weeks = () => runs[0].weeks;
const managed = (w) => w.games[0];
const team = (g) => (g.home === club ? 0 : 1);
const outcome = (g) => {
  const gap = g.score[team(g)] - g.score[1 - team(g)];
  return gap > 0 ? "W" : gap < 0 ? "L" : "D";
};
const words = { W: "Won", D: "Drew", L: "Lost" };
const link = (to, text, extra = "") => `<a href="#${to}" ${extra}>${text}</a>`;
const phrase = (list) => list.filter(Boolean).join(", ");
const player = (g, id) => esc(g.starting[0].names?.[id] || g.starting[1].names?.[id] || id);
const at = (d) => d.observation.minute || 0;

// Season page

function seasonHero() {
  const [us, them] = runs.map((r) => r.weeks.at(-1).row);
  const n = weeks().length;
  const played = count(n, "match", "matches");
  const title = `<h1>${clubName(club)} ${n === 38 ? "finished" : "stood"} ${ordinal(us.rank)}</h1>`;
  if (!them) {
    return `${title}<div class="hero run-0"><div class="big">${us.pts}</div><div>
      <p class="lead">${name(runs[0], 0)} won ${count(us.pts, "point")} in ${played}.</p>
      <p>${about(runs[0])}</p>
      <p>This is one season on its own, so there is no baseline to score it against.</p></div></div>`;
  }
  const pair = data.pair;
  const gap = us.pts - them.pts;
  const totals = `${name(runs[0], 0)} won ${count(us.pts, "point")}. The ${name(runs[1], 1, "baseline coach")} won ${them.pts}.`;
  const same = `Each managed ${clubName(club)} through the same ${n === 1 ? "match" : played}, with the same starting squad and opponents.`;
  if (pair.delta == null) {
    const reason = pair.exclusion || "Only full 38-match seasons are scored.";
    return `${title}<p class="notice"><b>This run has no score.</b> ${esc(reason)}</p>
      <div class="hero"><div><p class="lead">${totals}</p><p>${same}</p></div></div>`;
  }
  const average =
    data.mean == null
      ? "<p>The run has no overall score until every planned season is complete.</p>"
      : data.n > 1
        ? `<p>This is one of ${data.n} seasons in the run. The average score is ${signed(data.mean)}.</p>`
        : "";
  return `${title}<div class="hero run-${gap < 0 ? 1 : 0}"><div class="big">${signed(gap)}</div><div>
    <p class="lead">${totals}</p><p>${same} The gap in points is the score.</p>${average}</div></div>`;
}

// With a baseline, each block is one point of difference. Without one, a
// column grows as the club climbs, so a full column means first place.
function chart() {
  const ws = weeks(),
    n = ws.length,
    paired = runs.length > 1;
  const values = ws.map((w, i) =>
    paired ? w.row.pts - runs[1].weeks[i].row.pts : 21 - w.row.rank,
  );
  const high = Math.max(0, ...values),
    low = Math.min(0, ...values);
  const unit = Math.max(4, Math.min(10, Math.floor(200 / Math.max(1, high - low))));
  const top = values.indexOf(high),
    bottom = values.indexOf(low),
    last = n - 1;
  const marked = [last];
  for (const i of [high > 0 && top, low < 0 && bottom])
    if (i !== false && Math.abs(i - last) > 2) marked.push(i);
  // Leave room for the numbers above the tallest and below the lowest bars.
  const zero = -low * unit + (low < 0 ? 28 : 2);
  const plot = zero + high * unit + 28;
  const ticks = new Set([1, 10, 20, 30, 38]);
  const tag = (v) => (paired ? signed(v) : ordinal(21 - v));
  const title = !paired
    ? `League position <small>Taller is better. A full column is 1st.</small>`
    : `Points ahead of the baseline <small>1 block = 1 point.${low < 0 ? ` <span class="name run-1">Blue</span> means behind.` : ""}</small>`;
  return `<h2>${title}</h2>
  <div class="strip ${n < 10 ? "few" : ""}" style="--n:${n};--unit:${unit}px;--zero:${zero}px;--plot:${plot}px">
    <div class="labels">${each((r, i) => `<span class="name run-${i}" title="${label(r)}">${label(r)}</span>`)}<span>Match</span></div>
    <div class="columns">${ws
      .map((w, i) => {
        const v = values[i];
        // Lift each number clear of its taller neighbours.
        const lift = Math.max(...values.slice(Math.max(0, i - 4), i + 3)) - Math.max(v, 0);
        const number = marked.includes(i) ? `<b style="--lift:${Math.max(0, lift)}">${tag(v)}</b>` : "";
        return `<a class="match" href="#${SEASON + 1 + i}" data-week="${i}" aria-label="${esc(readout(i).replace(/<[^>]+>/g, ""))}">
        <span class="bar"><span class="blocks run-${v < 0 ? 1 : 0} ${v < 0 ? "below" : ""}" style="--v:${Math.abs(v)}">${number}</span></span>
        ${each((r, j) => {
          const o = outcome(managed(r.weeks[i]));
          return `<span class="result run-${j} ${o}">${o}</span>`;
        })}
        <span class="week">${n < 10 || ticks.has(i + 1) ? i + 1 : ""}</span></a>`;
      })
      .join("")}</div>
  </div>
  <p id="readout">${hint()}</p>`;
}
const hint = () => "Each column is a match. Pick one to see what happened in it.";
function readout(i) {
  return `<b>Match ${i + 1}, ${fixture(managed(weeks()[i]))}.</b> ${runs
    .map((r, j) => `${name(r, j)} ${managed(r.weeks[i]).score.join("-")}`)
    .join(", ")}.`;
}

function fixtures(indexes) {
  return `<table class="fixtures"><thead><tr><th>#</th><th class="club">Match</th>${each((r, i) => `<th>${name(r, i)}</th>`)}</tr></thead><tbody>
  ${indexes
    .map((i) => {
      const to = SEASON + 1 + i;
      return `<tr><td>${i + 1}</td><td class="club">${link(to, fixture(managed(weeks()[i])))}</td>${each((r, j) => {
        const g = managed(r.weeks[i]),
          o = outcome(g);
        return `<td>${link(to, `<span class="score">${g.score.join("-")}</span><span class="result run-${j} ${o}" title="${words[o]}">${o}</span>`, 'tabindex="-1"')}</td>`;
      })}</tr>`;
    })
    .join("")}</tbody></table>`;
}
// The matches where the managers took different points explain the score.
function swings() {
  if (runs.length < 2) return "";
  const points = { W: 3, D: 1, L: 0 };
  const list = weeks()
    .map((_, i) => {
      const [a, b] = runs.map((r) => points[outcome(managed(r.weeks[i]))]);
      return [i, a - b];
    })
    .filter(([, gap]) => gap);
  if (!list.length) return "";
  const gained = list.filter(([, gap]) => gap > 0).length;
  return `<h2>Where the gap came from</h2>
  <p>The managers took different points from ${list.length} of ${weeks().length} matches. ${label(runs[0])} did better in ${gained} and worse in ${list.length - gained}. These are the biggest swings.</p>
  <br>${fixtures(
    list
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]) || a[0] - b[0])
      .slice(0, 6)
      .map(([i]) => i)
      .sort((a, b) => a - b),
  )}`;
}

function listPage() {
  return `<h1>All matches</h1><br><p class="quiet">Home team first. Pick a match to open it.</p><br>${fixtures(weeks().map((_, i) => i))}`;
}

// Standings and squad

function tablePage() {
  const w = tableWeek;
  const cols = { rank: "#", club: "Club", w: "W", d: "D", l: "L", gd: "GD", pts: "Pts" };
  const optional = (k) => (["w", "d", "l"].includes(k) ? "optional" : "");
  return `<h1>League table</h1>
  <div class="steps"><label>After match <select id="week">${weeks()
    .map((_, i) => `<option value="${i}" ${i === w ? "selected" : ""}>${i + 1}</option>`)
    .join("")}</select></label></div>
  <div class="pair">${each(
    (r, i) => `<section class="run-${i}"><h2 class="name">${label(r)}</h2><table class="standings"><thead><tr>${Object.entries(
      cols,
    )
      .map(([k, v]) => `<th class="${k === "club" ? k : optional(k)}">${v}</th>`)
      .join("")}</tr></thead><tbody>${r.weeks[w].table
      .map(
        (row) =>
          `<tr class="${row.club === club ? "here" : ""}">${Object.keys(cols)
            .map((k) => `<td class="${k === "club" ? k : optional(k)}">${k === "club" ? clubName(row.club) : row[k]}</td>`)
            .join("")}</tr>`,
      )
      .join("")}</tbody></table></section>`,
  )}</div>`;
}
function squadPage() {
  return `<h1>Signings and injuries</h1><div class="pair">${each((r, i) => {
    const signings = r.weeks.flatMap((w) => w.transfers).filter((t) => t.club === club);
    const names = Object.assign({}, ...r.weeks.map((w) => managed(w).starting[team(managed(w))].names));
    const row = (week, text, end) =>
      `<tr><td>${week}</td><td class="club">${text}</td><td>${end}</td></tr>`;
    const news = r.weeks.flatMap((w, k) =>
      w.news.map((n) =>
        row(
          k + 1,
          esc(names[n.injury || n.callup] || n.injury || n.callup),
          n.injury ? "out " + count(n.weeks, "week") : "called up",
        ),
      ),
    );
    const table = (rows, end) =>
      `<table><thead><tr><th>Match</th><th class="club">Player</th><th>${end}</th></tr></thead><tbody>${rows.join("")}</tbody></table>`;
    const spent = signings.reduce((sum, t) => sum + t.fee, 0);
    return `<section class="run-${i}"><h2 class="name">${label(r)}</h2>
    <h3>${signings.length ? `Signed ${count(signings.length, "player")} for £${spent}m` : "No signings"}</h3>
    ${signings.length ? table(signings.map((t) => row(t.week, esc(t.name || t.id), `£${t.fee}m`)), "Fee") : ""}
    <h3>${news.length ? "Injuries and call-ups" : "No injuries or call-ups"}</h3>${news.length ? table(news, "News") : ""}</section>`;
  })}</div>`;
}

// Match pages

const press = { high: "high press", balanced: "balanced press", low: "low press" };
const route = { wide: "attack down the wings", central: "play through the middle", direct: "play direct" };
const cover = {
  left: "protect the left",
  right: "protect the right",
  center: "protect the middle",
  balanced: "cover both sides",
};
const capital = (s) => s[0].toUpperCase() + s.slice(1);
// Describe an action as short lines, or nothing when the plan was kept.
function plan(p, g) {
  const live = "stop" in p;
  const lines = [
    p.sign && "Signs " + player(g, p.sign),
    phrase([p.formation, press[p.press], route[p.route]]),
    phrase([
      (live || p.cover !== "balanced") && cover[p.cover],
      p.outlet ? "keep a forward up" : live && p.outlet === false && "bring the forward back",
    ]),
    live && p.slots && "change positions",
    ...(p.subs || []).map(([off, on]) => `${player(g, on)} on for ${player(g, off)}`),
  ];
  return lines.filter(Boolean).map(capital);
}
const reasons = { late_goal: "after a late goal", red: "after a red card", injury: "after an injury" };
function choice(d, g) {
  const lines = plan(d.action, g);
  return `${lines.length ? lines.map((l) => `<div>${l}</div>`).join("") : '<div class="hold">No change</div>'}
  ${d.fallback ? '<div class="hold">The simulator chose this after the manager failed to answer.</div>' : ""}
  ${d.note ? `<blockquote>${esc(d.note)}</blockquote>` : ""}`;
}
// Goals, red cards, injuries and forced changes tell the story. Bookings and
// missed chances stay on the events view.
function moments(r, w) {
  const g = managed(w),
    us = team(g),
    score = [0, 0],
    list = [];
  const add = (minute, order, html) => list.push({ minute, order, html });
  for (const e of g.events) {
    const ours = e.team === us;
    const side = clubName(e.team ? g.away : g.home);
    if (e.outcome === "goal") {
      score[e.team]++;
      add(
        e.minute,
        1,
        `<div class="line ${ours ? "goal" : "against"}"><span>${ours ? "GOAL" : side + " goal,"} ${player(g, e.player)}</span><b>${score.join("-")}</b></div>`,
      );
    } else if (e.kind === "red") add(e.minute, 1, `<div>${side} red card, ${player(g, e.player)}</div>`);
    else if (e.kind === "injury" && ours) add(e.minute, 1, `<div>${player(g, e.player)} injured</div>`);
    else if (e.kind === "emergency" && ours && e.subs?.length)
      add(
        e.minute,
        3,
        `<div class="hold">Forced: ${e.subs.map(([off, on]) => `${player(g, on)} on for ${player(g, off)}`).join(", ")}</div>`,
      );
  }
  for (const d of w.decisions) add(at(d), at(d) ? 2 : 0, choice(d, g));
  return list.sort((a, b) => a.minute - b.minute || a.order - b.order);
}
function story(k) {
  const all = runs.map((r) => moments(r, r.weeks[k]));
  const minutes = [...new Set(all.flat().map((m) => m.minute))].sort((a, b) => a - b);
  return `<div class="story" style="--runs:${runs.length}"><div></div>${each((r, i) => {
    const g = managed(r.weeks[k]);
    return `<div class="versus run-${i}"><span>${label(r)}</span><strong>${g.score.join("-")}</strong><span>${words[outcome(g)]}</span></div>`;
  })}${minutes
    .map(
      (t) =>
        `<div class="minute">${t === 90 ? "90'" : time(t)}</div>${all
          .map((list, i) => `<div class="run-${i}">${list.filter((m) => m.minute === t).map((m) => m.html).join("")}</div>`)
          .join("")}`,
    )
    .join("")}</div>`;
}

const raw = (title, value) =>
  `<details><summary>${title}</summary><pre>${esc(JSON.stringify(value, null, 2))}</pre></details>`;
function notebook(list, title) {
  if (!list?.length) return "";
  return `<section class="notebook"><h3>${title}</h3>${list
    .map(
      (e) =>
        `<details><summary>${esc(e.request?.op || "Invalid request")}</summary>
      <pre>${esc(JSON.stringify(e.request, null, 2))}</pre><pre>${esc(JSON.stringify(e.result, null, 2))}</pre></details>`,
    )
    .join("")}</section>`;
}
function saw(o) {
  if (o.phase === "prematch")
    return `Scouts expect ${clubName(o.opponent)} to play ${esc(o.scout.formation)}. ${count(o.squad.filter((p) => !p.out).length, "player")} available.`;
  const [us, them] = o.score;
  const state = us === them ? "Level" : us > them ? "Leading" : "Trailing";
  const short = o.counts[0] === 11 && o.counts[1] === 11 ? "" : `, ${o.counts.join(" players against ")}`;
  const why = o.reasons?.map((r) => reasons[r]).filter(Boolean);
  return `${why?.length ? `Asked ${why.join(" and ")}. ` : ""}${state} ${us}-${them}${short}. Shots since the last decision: ${o.recent.us.shots} for, ${o.recent.them.shots} against.`;
}
function decisionsView(k) {
  return `<div class="pair">${each((r, i) => {
    const w = r.weeks[k],
      g = managed(w);
    return `<section class="run-${i}"><h2 class="name">${label(r)}</h2>${w.decisions
      .map(
        (d) => `<div class="decision"><div class="minute">${time(at(d))}</div>
      ${choice(d, g)}<p class="quiet">${saw(d.observation)}</p>
      ${notebook(d.notebook, "Notebook before this choice")}
      ${raw("Everything the manager saw", d.observation)}
      ${raw("The exact answer", { action: d.numbered_action ?? d.action, errors: d.errors, note: d.note })}
      ${notebook(d.reflection, "Notebook after full time")}</div>`,
      )
      .join("")}</section>`;
  })}</div>`;
}

function pitch(g, t, minute) {
  const side = g.starting[t];
  let { xi, slots, plan: shape } = side;
  for (const e of g.events.filter((e) => e.team === t && e.minute <= minute)) {
    if (e.xi) ({ xi, slots, plan: shape } = e);
    if (["red", "injury"].includes(e.kind)) xi = xi.filter((id) => id !== e.player);
  }
  const assigned = new Map(Object.entries(slots || {}).map(([slot, id]) => [id, slot]));
  const role = (id) => {
    const slot = assigned.get(id);
    if (!slot) return side.roles[id];
    if (slot === "GK") return "G";
    if (["LB", "LCB", "RCB", "RB"].includes(slot)) return "D";
    return slot.endsWith("M") ? "M" : "F";
  };
  return `<h3>${clubName(t ? g.away : g.home)}, ${esc(shape.formation)}</h3>
  <div class="pitch">${["F", "M", "D", "G"]
    .map(
      (line) =>
        `<div>${xi
          .filter((id) => role(id) === line)
          .map((id) => `<span>${assigned.has(id) ? `<b>${esc(assigned.get(id))}</b>` : ""}${player(g, id)}</span>`)
          .join("")}</div>`,
    )
    .join("")}</div>
  <p class="quiet">${capital(phrase([press[shape.press], route[shape.route], cover[shape.cover]]))}.</p>`;
}
function lineupsView(k) {
  return `<div class="steps">${[0, 45, 60, 75, 90]
    .map((t) => `<button data-moment="${t}" aria-pressed="${t === moment}">${{ 0: "Kickoff", 90: "Full time" }[t] ?? t + "'"}</button>`)
    .join("")}</div><div class="pair">${each((r, i) => {
    const g = managed(r.weeks[k]),
      us = team(g);
    return `<section class="run-${i}"><h2 class="name">${label(r)}</h2>${pitch(g, us, moment)}${pitch(g, 1 - us, moment)}</section>`;
  })}</div>`;
}

const kinds = {
  goal: "Goal",
  red: "Red card",
  yellow: "Yellow card",
  injury: "Injury",
  knock: "Knock",
  miss: "Shot off target",
  save: "Shot saved",
  block: "Shot blocked",
  turnover: "Lost the ball",
  progress: "Attack",
  fatigue: "Tiring",
  change: "Plan",
  emergency: "Forced change",
};
function eventsView(k) {
  return `<div class="pair">${each((r, i) => {
    const g = managed(r.weeks[k]),
      by = [0, 1].map((t) => g.events.filter((e) => e.team === t));
    const stat = (text, fn) => `<tr><td class="club">${text}</td><td>${fn(by[0])}</td><td>${fn(by[1])}</td></tr>`;
    return `<section class="run-${i}"><h2 class="name">${label(r)}</h2>
    <table><thead><tr><th class="club"></th><th>${esc(g.home)}</th><th>${esc(g.away)}</th></tr></thead><tbody>
    ${stat("Shots", (es) => es.filter((e) => e.kind === "shot").length)}
    ${stat("Expected goals", (es) => es.reduce((sum, e) => sum + (e.xg || 0), 0).toFixed(2))}
    ${stat("Attacks into the box", (es) => es.filter((e) => e.zone === "box").length)}</tbody></table>
    <p class="quiet">Expected goals adds up how likely each shot was to go in.</p><br>
    <div class="feed">${g.events
      .map((e) => {
        const key = e.outcome || e.kind;
        const detail = [
          e.player && player(g, e.player),
          e.second && "second yellow",
          e.weeks && "out " + count(e.weeks, "week"),
          e.plan && plan({ ...e.plan, subs: e.subs }, g).join(". "),
          e.xg && Math.round(e.xg * 100) + "% chance",
        ].filter(Boolean);
        return `<div class="line"><span class="minute">${e.minute}'</span><span class="${key === "goal" && e.team === team(g) ? "goal" : ""}">${esc(kinds[key] || key)}, ${clubName(e.team ? g.away : g.home)}${detail.length ? `<br><span class="quiet">${detail.join(", ")}</span>` : ""}</span></div>`;
      })
      .join("")}</div></section>`;
  })}</div>`;
}
const tabs = (extra = "") =>
  `<div class="steps">${Object.entries(views)
    .map(([k, v]) => `<button data-view="${k}" aria-pressed="${k === view}">${v}</button>`)
    .join("")}${extra}</div>`;
const matchView = (k) =>
  ({ story, decisions: decisionsView, lineups: lineupsView, events: eventsView })[view](k);
function matchPage(k) {
  const n = weeks().length;
  return `<h1>Match ${k + 1}: ${fixture(managed(weeks()[k]))}</h1>
  ${tabs(`<span class="turn">${k ? link(SEASON + k, "← Previous match") : ""}${k + 1 < n ? link(SEASON + k + 2, "Next match →") : ""}</span>`)}${matchView(k)}
  ${view === "story" ? '<br><p class="quiet">Managers can change the plan at half time, 60 and 75 minutes. An injury, a red card or a late goal can give them an extra chance.</p>' : ""}`;
}

// Saved match situations

function casePage(c) {
  const s = c.summary,
    d = runs[0].weeks[0].decisions[0],
    o = d.observation;
  const [title, signal] = cases[c.name];
  const row = (text, values) =>
    `<tr><td class="club">${text}</td>${values.map((v) => `<td>${v}</td>`).join("")}</tr>`;
  const [us, them] = o.score;
  const state = us === them ? "are level" : us > them ? "lead" : "trail";
  return `<h1>${title}</h1><br>
  <p class="lead">${at(d)} minutes played. Fulham ${state} ${us}-${them} against Brentford${o.counts[0] < 11 ? `, with ${o.counts[0]} players` : ""}.</p>
  <p class="quiet">${name(runs[0], 0)} gets one decision. We then play out the rest of the match ${s.rows.length} times, with that decision and without it.</p>
  <h2>Average over ${s.rows.length} matches</h2>
  <table><thead><tr><th class="club"></th>${each((r, i) => `<th>${name(r, i)}</th>`)}</tr></thead><tbody>
  ${row("Points", s.means.points)}${row(signal, s.means.signal)}</tbody></table>
  <h2>One of those matches</h2>${tabs()}${matchView(0)}`;
}

function helpPage() {
  const s = runs[0].settings;
  const intro = data.cases
    ? `<p>Win the Prem tests whether an AI can manage a football club. These pages drop a manager into a match that is already under way, ask for one decision, and check whether it helped.</p>`
    : `<p>Win the Prem tests whether an AI can manage a football club. A manager takes one Premier League club through a simulated season. It picks the team, sets the tactics, and can react during matches and sign players when the run allows it.</p>
    <p>A scripted baseline coach plays the same season with the same club. The score is how many more league points the manager wins.</p>`;
  return `<h1>What is this?</h1><br>${intro}
  <h2>The managers</h2>${each((r, i) => {
    const x = r.result;
    const tried = x?.assigned_decisions
      ? `, ${x.first_attempt_valid} of ${x.assigned_decisions} valid on the first try`
      : "";
    return `<h3>${name(r, i)}</h3><p>${about(r)}</p>${
      x
        ? `<p class="quiet">${count(x.decisions, "decision")}${tried}. ${x.fallbacks ? count(x.fallbacks, "scripted fallback") + ". " : ""}${x.calls ? count(x.calls, "model call") + (x.cost == null ? "" : ` costing $${x.cost.toFixed(2)}`) + "." : ""}</p>`
        : ""
    }`;
  })}
  <h2>This run</h2>
  <p>${s ? `${s.roster === "2026-27" ? "Real 2026/27 squads" : "Made-up players"}, ${esc(s.preset)} season, seed ${s.seed}. ` : ""}Every result here is simulated.</p>
  <h2>Getting around</h2>
  <p>Every page has a number, like an old TV text service. Type three digits to jump there. ${data.cases ? `The situations are ${CASES} to ${CASES + data.cases.length - 1}.` : `The season is ${SEASON}, and match 8 is ${SEASON + 8}. On a match page, the left and right arrow keys move between matches.`}</p>`;
}

// Navigation

const keys = () =>
  data.cases
    ? data.cases.map((c, i) => [CASES + i, cases[c.name][0]]).concat([[HELP, "What is this?"]])
    : [
        [SEASON, "Season"],
        [LIST, "Matches"],
        [TABLE, "Table"],
        [SQUAD, "Squad"],
        [HELP, "What is this?"],
      ];
const colors = ["#ff4b3e", "#3ddc5b", "#ffe600", "#29d3e6", "#ffffff"];
const isMatch = (p) => !data.cases && p > SEASON && p <= SEASON + weeks().length;
const exists = (p) => isMatch(p) || keys().some(([k]) => k === p);
function render() {
  if (data.cases && page !== HELP) runs = data.cases[page - CASES].runs;
  const body = isMatch(page)
    ? matchPage(page - SEASON - 1)
    : data.cases && page !== HELP
      ? casePage(data.cases[page - CASES])
      : {
          [SEASON]: () => seasonHero() + chart() + swings(),
          [LIST]: listPage,
          [TABLE]: tablePage,
          [SQUAD]: squadPage,
          [HELP]: helpPage,
        }[page]();
  $("number").textContent = "P" + page;
  $("content").innerHTML = body;
  $("keys").innerHTML = keys()
    .map(([p, text], i) =>
      link(
        p,
        `<i>${p} </i>${text}`,
        `style="--key:${data.cases && p === HELP ? "#ffffff" : colors[i]}" ${p === page || (p === LIST && isMatch(page)) ? 'aria-current="page"' : ""}`,
      ),
    )
    .join("");
}
// Links are plain #page anchors, so back, forward and copied links just work.
function show() {
  const p = +location.hash.slice(1);
  page = exists(p) ? p : keys()[0][0];
  render();
  window.scrollTo(0, 0);
}
const go = (p) => {
  location.hash = p;
};
addEventListener("hashchange", () => {
  show();
  $("content").focus({ preventScroll: true });
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.view) view = b.dataset.view;
  if (b.dataset.moment) moment = +b.dataset.moment;
  const attribute = b.dataset.view ? "view" : "moment",
    value = b.dataset[attribute];
  render();
  document.querySelector(`[data-${attribute}="${value}"]`)?.focus();
});
document.addEventListener("change", (e) => {
  if (e.target.id !== "week") return;
  tableWeek = +e.target.value;
  render();
  $("week").focus();
});
for (const type of ["mouseover", "focusin"])
  document.addEventListener(type, (e) => {
    const match = e.target.closest?.(".match");
    if ($("readout")) $("readout").innerHTML = match ? readout(+match.dataset.week) : hint();
  });
let typed = "",
  typing;
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.target.closest("select, input, pre")) return;
  if (e.key === "ArrowLeft" && isMatch(page) && isMatch(page - 1)) return go(page - 1);
  if (e.key === "ArrowRight" && isMatch(page) && isMatch(page + 1)) return go(page + 1);
  if (!/^[0-9]$/.test(e.key)) return;
  clearTimeout(typing);
  typed += e.key;
  $("number").textContent = "P" + typed.padEnd(3, "-");
  typing = setTimeout(() => {
    typed = "";
    $("number").textContent = "P" + page;
  }, 1500);
  if (typed.length === 3) {
    clearTimeout(typing);
    const p = +typed;
    typed = "";
    if (exists(p)) go(p);
    else $("number").textContent = "P" + page;
  }
});
async function init() {
  const bytes = Uint8Array.from(atob("__BUNDLE__"), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  data = await new Response(stream).json();
  runs = data.runs ?? data.cases[0].runs;
  club = runs[0].settings?.club ?? "FUL";
  tableWeek = weeks().length - 1;
  $("season").textContent =
    runs[0].settings?.roster === "2026-27" ? "Simulated 2026/27" : "Simulated";
  show();
}
init().catch((e) => {
  console.error(e);
  $("content").textContent =
    "Could not open this replay. Use a current browser with gzip decompression support.";
});
