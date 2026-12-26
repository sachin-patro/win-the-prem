const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const names = {
  strongest: "Strongest XI",
  adaptive: "Adaptive",
  hold: "No changes",
  human: "Human",
  fake: "Test manager",
};
const cases = {
  protect: "Protect a lead",
  press: "Play through a press",
  chase: "Chase an equalizer",
};
const ordinal = (n) => n + ({ 1: "st", 2: "nd", 3: "rd" }[n] || "th");
const timeLabel = (t) => (t === 0 ? "Kickoff" : t === 90 ? "Full time" : t + "′");
const label = (r) => esc(Object.hasOwn(names, r.label) ? names[r.label] : r.label);
const clubName = (code) => esc(data.clubs[code] || code);
const fixture = (game) => clubName(game.home) + " vs " + clubName(game.away);
const chevron =
  '<svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const teamColors = {
  ARS: "df1532 ffffff",
  AVL: "772749 a2dafe",
  BOU: "d72337 191919",
  BRE: "e32a3e ffffff",
  BHA: "2364d0 ffffff",
  CHE: "204ed7",
  CRY: "2551bf e01d32",
  EVE: "1548bd",
  FUL: "ffffff 222831",
  IPS: "1054c0",
  LEI: "194ec4",
  LIV: "cf122e",
  MCI: "86cef0",
  MUN: "d51c25",
  NEW: "191919 ffffff",
  NFO: "ed2538",
  SOU: "d62127 ffffff",
  TOT: "ffffff 192455",
  WHU: "712637 98ceee",
  WOL: "ffae1c",
  COV: "9bd8f9",
  HUL: "ffa617 21242b",
  LEE: "ffffff",
  SUN: "eb243b ffffff",
};
function shirt(code) {
  const [body, trim] = teamColors[code].split(" ");
  const stripes = ["BOU", "BRE", "BHA", "CRY", "NEW", "SOU", "HUL", "SUN"].includes(code);
  return `<svg viewBox="0 0 32 32" class="shirt" aria-hidden="true">
 <path d="M11 3Q16 10 21 3L27 5L31 13L25 16L24 13V29H8V13L7 16L1 13L5 5Z" stroke="#182657" stroke-opacity=".22" fill="#${body}"/>
 ${stripes ? `<path d="M11 5v24m10-24v24" stroke="#${trim}" stroke-width="4"/>` : trim ? `<path d="M5 5 1 13 7 16 10 4M27 5 31 13 25 16 22 4" fill="#${trim}"/>` : ""}
 <path d="M11 3Q16 11 21 3M10 27h12" stroke="#101b39" stroke-opacity=".2" fill="none" stroke-width="2"/></svg>`;
}

let data,
  runs,
  club,
  scenario,
  week,
  game = 0,
  minute = 90,
  metric = "rank",
  page = "Overview",
  panel = "Highlights",
  matchOpen = false;
let returnScroll = 0;
const visible = () => ($("compare").checked ? runs : runs.slice(0, 1));
const weeks = () => runs[0].weeks;
const byRun = (fn) => visible().map(fn).join("");
const columns = (fn) =>
  `<div class="columns">${byRun((r, i) => `<article>${visible().length > 1 ? tag(r, i) : ""}${fn(r, i)}</article>`)}</div>`;
const tag = (r, i) => `<span class="tag manager-${i}">${label(r)}</span>`;
const option = (text, i, value) =>
  `<option value="${i}" ${value === i ? "selected" : ""}>${text}</option>`;
const buttons = (items, selected, attr) =>
  items
    .map((s) => `<button data-${attr}="${s}" aria-pressed="${selected === s}">${s}</button>`)
    .join("");
const selectWeek = () =>
  `<select id="week" aria-label="Matchweek">${weeks()
    .map((_, i) => option("Week " + (i + 1), i, week))
    .join("")}</select>`;

function about() {
  const intro = {
    strongest:
      "Picks the highest-rated available players for a 4-4-2 and sticks with that plan. Makes no transfers.",
    adaptive:
      "A scripted manager that considers fitness, form and opponents. It can sign players, change tactics and make substitutions.",
    hold: "Keeps the original plan for the remainder of the match.",
  };
  const s = runs[0].settings;
  $("settings").innerHTML =
    runs
      .map(
        (
          r,
        ) => `<h3>${label(r)}</h3><p>${Object.hasOwn(intro, r.label) ? intro[r.label] : "Controls " + clubName(club) + " at each decision."}</p>
 ${r.result ? `<small>${r.result.decisions} decisions · ${r.result.invalid} invalid submissions · ${r.result.attempts == null ? r.result.fallbacks + " historical fallbacks" : r.result.attempts + " attempts" + (r.result.assigned_decisions ? " · " + r.result.first_attempt_valid + "/" + r.result.assigned_decisions + " valid first try" : "")} · ${r.result.calls} model calls</small>` : ""}`,
      )
      .join("") +
    (s
      ? `<h3>Run settings</h3><p>${s.roster === "2026-27" ? "2026/27 squads" : "Simulated players"} · ${esc(s.preset)} · Seed ${s.seed}</p>
 ${data.pair ? `<p>Both managers start with the same club and schedule. We compare their league points after 38 matches.</p>${data.n > 1 && data.mean != null ? `<p>Average points difference across ${data.n} pairs is ${data.mean}.</p>` : ""}` : ""}`
      : `<p>This is one example from ${scenario.summary.rows.length} paired simulations, using seed ${scenario.summary.example_seed}.</p>`);
  $("details").showModal();
}

// Standings and club news follow the selected week. The overview always
// describes the complete run, including when returning from an earlier match.
const summaryWeek = () => (["Table", "Club"].includes(page) ? week : weeks().length - 1);
function seasonHeader() {
  const current = runs[0].settings.roster === "2026-27";
  $("result").innerHTML =
    `<div class="eyebrow">Premier League &nbsp; / &nbsp; ${current ? "2026/27" : "Simulated squads"}</div>
 <h1>${clubName(club)}</h1>
 <div class="manager">Manager · ${label(runs[0])} &nbsp;·&nbsp; ${summaryWeek() + 1} ${summaryWeek() === 0 ? "match" : "matches"}</div>
 <div class="numbers">${["Position", "Points", "Wins", "Draws", "Losses"]
   .map((text, i) => {
     const r = weeks()[summaryWeek()].row;
     return `<div><strong>${[ordinal(r.rank), r.pts, r.w, r.d, r.l][i]}</strong>${text}</div>`;
   })
   .join("")}</div>`;
}
function comparison() {
  if (visible().length < 2) return "";
  if (scenario) {
    const s = scenario.summary,
      signal = {
        entries_against: "Opponent box entries",
        own_third_losses: "Possession lost near goal",
        shots: "Shots",
      }[s.metric];
    return `<details class="summary"><summary>Averages over ${s.rows.length} simulations</summary>${byRun((r, i) => `<p>${tag(r, i)} · ${s.means.points[i]} points · ${signal} ${s.means.signal[i]}</p>`)}</details>`;
  }
  const gap = runs[0].weeks[summaryWeek()].row.pts - runs[1].weeks[summaryWeek()].row.pts;
  const margin =
    gap === 0
      ? "level on points"
      : Math.abs(gap) +
        " point" +
        (Math.abs(gap) === 1 ? "" : "s") +
        " " +
        (gap > 0 ? "ahead" : "behind");
  return `<div class="summary">${byRun((r, i) => `<span>${tag(r, i)} &nbsp; ${ordinal(r.weeks[summaryWeek()].row.rank)} · ${r.weeks[summaryWeek()].row.pts} pts</span>`)}
 <span>${label(runs[0])} is ${margin} after ${summaryWeek() + 1} ${summaryWeek() === 0 ? "match" : "matches"}.</span></div>`;
}
function chart() {
  const rank = metric === "rank",
    n = weeks().length;
  const max = rank
    ? 20
    : Math.max(4, Math.ceil(Math.max(...visible().map((r) => r.weeks.at(-1).row.pts)) / 4) * 4);
  const ticks = rank ? [1, 5, 10, 15, 20] : [max, max * 0.75, max / 2, max * 0.25, 0];
  const x = (i) => (n === 1 ? 50 : (100 * i) / (n - 1)),
    y = (v) => (rank ? (100 * (v - 1)) / 19 : 100 * (1 - v / max));
  const shape = (r, i) => {
    const coords = r.weeks.map((w, j) => x(j) + "," + y(w.row[metric])).join(" ");
    return `<g class="manager-${i}">${i ? "" : `<polygon points="0,100 ${coords} 100,100" fill="url(#wash)"/>`}
 <polyline points="${coords}" fill="none" stroke="var(--line)" stroke-dasharray="${i ? "6 4" : "none"}" stroke-width="2.6" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></g>`;
  };
  const tickWeeks =
    n <= 5
      ? Array.from({ length: n }, (_, i) => i)
      : [0, ...[1, 2, 3].map((k) => Math.round((n * k) / 4) - 1), n - 1];
  const top = weeks().filter((w) => w.row.rank <= 4).length;
  const final = weeks().at(-1).row;
  return `<article class="trend"><div class="row"><h2>Season progress</h2>
 <div class="segment">${buttons(["Position", "Points"], rank ? "Position" : "Points", "metric")}</div></div>
 <div class="plot">
 ${ticks.map((t) => `<div class="grid" style="top:${y(t)}%"><span>${t}</span></div>`).join("")}
 ${tickWeeks.map((t) => `<span class="axis" style="left:${x(t)}%">${t === 0 ? "Wk " : ""}${t + 1}</span>`).join("")}
 <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="#3b70ff" stop-opacity=".18"/><stop offset="1" stop-color="#3b70ff" stop-opacity="0"/></linearGradient></defs>${byRun(shape)}</svg>
 ${weeks()
   .map(
     (
       w,
       i,
     ) => `<button class="point" data-open="${i}" style="left:${x(i)}%;width:${Math.min(16, 100 / Math.max(1, n - 1))}%" aria-label="Week ${i + 1}, ${fixture(w.games[0])}, ${ordinal(w.row.rank)}, ${w.row.pts} points">
 ${byRun((r, j) => `<i class="manager-${j}" style="top:${y(r.weeks[i].row[metric])}%"></i>`)}
 <span class="tip ${x(i) < 30 ? "start" : x(i) > 70 ? "end" : ""}">Week ${i + 1}<br>${byRun((r, j) => `<span>${visible().length > 1 ? label(r) + " · " : ""}${rank ? ordinal(r.weeks[i].row.rank) : r.weeks[i].row.pts + " pts"}</span>`)}</span></button>`,
   )
   .join("")}
 </div><p class="caption">${rank ? `${clubName(club)} spent <b>${top} of ${n} weeks</b> in the top four.` : `${clubName(club)} averaged <b>${(final.pts / n).toFixed(2)} points</b> per match.`}</p></article>`;
}

function results(recent) {
  const n = weeks().length;
  return `<article class="results"><div class="row"><h2>${recent ? "Recent matches" : "All matches"}</h2>
 ${recent ? '<button class="link" data-page="Matches">View all ' + chevron + "</button>" : '<button class="link" data-league>Other fixtures ' + chevron + "</button>"}</div>
 ${weeks()
   .map((w, index) => {
     const i = recent ? n - 1 - index : index;
     if (recent && index >= 5) return "";
     const a = weeks()[i].games[0],
       home = a.home === club,
       opponent = home ? a.away : a.home;
     return `<button class="fixture" data-open="${i}">
 ${shirt(opponent)}<span>${clubName(opponent)}<small>Week ${i + 1} · ${home ? "Home" : "Away"}</small></span>
 ${byRun((r, j) => {
   const [us, them] = home ? r.weeks[i].games[0].score : [...r.weeks[i].games[0].score].reverse();
   const outcome = us > them ? "Win" : us === them ? "Draw" : "Loss";
   return `<strong class="manager-${j}" aria-label="${label(r)} ${outcome}, ${us} to ${them}">${us}–${them}</strong>${visible().length === 1 ? `<span class="badge ${outcome}" title="${outcome}">${outcome}</span>` : ""}`;
 })}${chevron}</button>`;
   })
   .join("")}</article>`;
}
function table(r) {
  const cols = {
    rank: "#",
    club: "Club",
    p: "P",
    w: "W",
    d: "D",
    l: "L",
    gf: "GF",
    ga: "GA",
    gd: "GD",
    pts: "Pts",
  };
  return `<table><thead><tr>${Object.values(cols)
    .map((k) => `<th>${k}</th>`)
    .join("")}</tr></thead><tbody>
 ${r.weeks[week].table
   .map(
     (row) =>
       `<tr class="${row.club === club ? "here" : ""}">${Object.keys(cols)
         .map((k) => `<td>${k === "club" ? shirt(row.club) + clubName(row.club) : row[k]}</td>`)
         .join("")}</tr>`,
   )
   .join("")}
 </tbody></table><small>P played · W wins · D draws · L losses · GF goals scored · GA goals conceded · GD goal difference</small>`;
}
function squad(r) {
  const past = r.weeks.slice(0, week + 1),
    transfers = past.flatMap((x) => x.transfers).filter((t) => t.club === club);
  const players = Object.assign(
    {},
    ...past.map((x) => x.games[0].starting[x.games[0].home === club ? 0 : 1].names),
  );
  const news = past
    .flatMap((x, i) =>
      x.news.map(
        (n) =>
          `<p>Week ${i + 1} · ${esc(players[n.injury || n.callup] || n.injury || n.callup)} ${n.injury ? "out for " + n.weeks + " week" + (n.weeks === 1 ? "" : "s") : "called up"}</p>`,
      ),
    )
    .reverse();
  return `<h2>Signings · £${transfers.reduce((sum, t) => sum + t.fee, 0)}m spent</h2>
 ${transfers.map((t) => `<p>Week ${t.week} · ${esc(t.name || t.id)} · £${t.fee}m</p>`).join("") || "<p>No signings yet.</p>"}
 <h3>Injuries and call-ups</h3>${news.join("") || "<p>No injuries or call-ups yet.</p>"}`;
}

// Match replay. Score and lineups follow the clock. Decisions can reveal
// the following interval, which is labelled separately from live events.
const player = (a, id) => esc(a.starting[0].names?.[id] || a.starting[1].names?.[id] || id);
const at = (d) => d.observation.minute || 0;
function plan(p, a) {
  if (p.hold) return "Kept the same plan";
  return (
    [
      p.sign && "Signed " + player(a, p.sign),
      p.formation,
      { high: "High press", balanced: "Balanced press", low: "Low press" }[p.press],
      { wide: "Attack down the wings", central: "Play through the middle", direct: "Play direct" }[
        p.route
      ],
      {
        left: "Protect the left",
        right: "Protect the right",
        center: "Protect the middle",
        balanced: "Cover both sides",
      }[p.cover],
      "outlet" in p ? (p.outlet ? "Keep a forward up" : "Drop back") : "",
      ...Object.entries(p.slots || {}).map(([slot, id]) => esc(slot) + " · " + player(a, id)),
      ...(p.subs || []).map(([out, sub]) => player(a, sub) + " on for " + player(a, out)),
    ]
      .filter(Boolean)
      .join(" · ") || "Kept the same plan"
  );
}
const events = {
  goal: "Goal",
  red: "Red card",
  yellow: "Yellow card",
  injury: "Injury",
  knock: "Knock",
  miss: "Shot off target",
  save: "Shot saved",
  block: "Shot blocked",
  turnover: "Lost possession",
  progress: "Attack",
  fatigue: "Tiring",
  change: "Tactical change",
  emergency: "Forced change",
};
function feed(list, a, full = false) {
  const entries = list.filter(
    (e) =>
      full ||
      e.outcome === "goal" ||
      ["red", "injury", "yellow", "change", "emergency"].includes(e.kind),
  );
  return (
    entries
      .map((e) => {
        const key = e.outcome || e.kind;
        const desc = [
          e.player && player(a, e.player),
          e.second && "Second yellow",
          e.weeks && "Out for " + e.weeks + " weeks",
          e.plan && plan(e.plan, a),
          full && e.xg && e.xg + " expected goals",
          full &&
            e.zone &&
            ({ own: "Defensive third", box: "Penalty area", final: "Final third" }[e.zone] ||
              esc(e.zone)),
          full && e.route && esc(e.route),
          full && e.pressure && esc(e.pressure) + " pressure",
        ]
          .filter(Boolean)
          .join(" · ");
        return `<div class="event ${esc(key)}"><b>${e.minute}′</b><div><strong>${esc(events[key] || key)}</strong> · ${clubName(e.team ? a.away : a.home)}${desc ? "<p>" + desc + "</p>" : ""}</div></div>`;
      })
      .join("") || '<p class="empty">No highlights in this interval.</p>'
  );
}
function pitch(a, ev, t) {
  const side = a.starting[t];
  let xi = side.xi,
    slots = side.slots,
    shape = side.plan;
  for (const e of ev.filter((e) => e.team === t)) {
    if (e.xi) {
      xi = e.xi;
      slots = e.slots;
      shape = e.plan;
    }
    if (["red", "injury"].includes(e.kind)) xi = xi.filter((id) => id !== e.player);
  }
  const assigned = new Map(Object.entries(slots || {}).map(([slot, id]) => [id, slot]));
  const roleOf = (id) => {
    const slot = assigned.get(id);
    if (!slot) return side.roles[id];
    if (slot === "GK") return "G";
    if (["LB", "LCB", "RCB", "RB"].includes(slot)) return "D";
    return slot.endsWith("M") ? "M" : "F";
  };
  return `<div class="lineup"><h3>${clubName(t ? a.away : a.home)} · ${esc(shape.formation)}</h3>
 <div class="pitch">${["F", "M", "D", "G"]
   .map(
     (role) =>
       `<div>${xi
         .filter((id) => roleOf(id) === role)
         .map((id) => `<span title="${player(a, id)}">${assigned.has(id) ? `<b>${esc(assigned.get(id))}</b>` : ""}${player(a, id).split(" ").at(-1)}</span>`)
         .join("")}</div>`,
   )
   .join("")}</div>
 <p>${plan(shape, a)}</p>
 <details><summary>Starting eleven and bench</summary><p>${side.xi.map((id) => player(a, id)).join(", ")}</p><p>Bench · ${side.bench.map((id) => player(a, id)).join(", ") || "None"}</p></details></div>`;
}
function notebook(events, title) {
  if (!events?.length) return "";
  return `<section class="notebook"><h3>${title}</h3>${events.map((e) => {
    const op = e.request?.op || "Invalid request";
    return `<details><summary>${esc(timeLabel(e.minute))} · ${esc(op)} · version ${esc(e.result.version)}</summary>
 <b>Request</b><pre>${esc(JSON.stringify(e.request, null, 2))}</pre>
 <b>Result</b><pre>${esc(JSON.stringify(e.result, null, 2))}</pre></details>`;
  }).join("")}</section>`;
}
function decisions(w, a) {
  const ds = w.decisions,
    i = ds.findLastIndex((d) => at(d) <= minute);
  if (i < 0) return `<p>The first decision comes at ${timeLabel(at(ds[0]))}.</p>`;
  const d = ds[i],
    o = d.observation,
    end = ds[i + 1] ? at(ds[i + 1]) : 90;
  const status =
    o.phase === "prematch"
      ? "Facing " + clubName(o.opponent)
      : (o.score[0] === o.score[1] ? "Level" : o.score[0] > o.score[1] ? "Leading" : "Trailing") +
        " " +
        o.score.join("–") +
        " · " +
        o.counts.join(" vs ") +
        " players";
  const context =
    o.phase === "prematch"
      ? `Scouts expect a ${esc(o.scout.formation)} formation. ${o.squad.filter((p) => !p.out).length} players available.`
      : `${clubName(o.opponent.club)} are playing ${esc(o.opponent.formation)}. Recent shots are ${o.recent.us.shots} for ${clubName(club)} and ${o.recent.them.shots} for ${clubName(o.opponent.club)}.`;
  const raw = (v) => `<pre>${esc(JSON.stringify(v, null, 2))}</pre>`;
  return `<small>${timeLabel(at(d))} · ${status}</small>
 <h3>${plan(d.action, a)}</h3>
 ${d.fallback ? "<p>Scripted fallback used.</p>" : ""}
 ${d.note ? `<p>Manager’s note · ${esc(d.note)}</p>` : ""}
 <p>${context}</p>
 ${notebook(d.notebook, "Manager’s notebook before this choice")}
 <details><summary>Technical details</summary><b>What the manager saw</b>${raw(o)}
 <b>Submitted action and validation</b>${raw({ action: d.numbered_action ?? d.action, errors: d.errors, note: d.note })}</details>
 <h3>What followed through ${timeLabel(end).toLowerCase()}</h3>
 ${feed(
   a.events.filter((e) => e.minute > at(d) && e.minute <= end),
   a,
 )}
 ${minute === 90 ? notebook(d.reflection, "Full-time reflection") : ""}`;
}
function matchCard(r) {
  const w = r.weeks[week],
    a = w.games[game],
    ev = a.events.filter((e) => e.minute <= minute);
  const teams = [a.home, a.away],
    groups = teams.map((_, i) => ev.filter((e) => e.team === i));
  const stat = (text, fn) =>
    `<div class="stat"><b>${fn(groups[0])}</b>${text}<b>${fn(groups[1])}</b></div>`;
  const goals = groups.map((es) => es.filter((e) => e.outcome === "goal").length);
  const score = `<div class="score">${teams.map((code) => `<span>${shirt(code)}${clubName(code)}</span>`).join(`<strong>${goals.join(" – ")}</strong>`)}</div>`;
  let body;
  if (panel === "Decisions") body = decisions(w, a);
  else if (panel === "Lineups")
    body = `<div class="lineups">${teams.map((_, t) => pitch(a, ev, t)).join("")}</div>`;
  else
    body = `<details class="stats"><summary>Match stats</summary>
 ${stat("Shots", (es) => es.filter((e) => e.kind === "shot").length)}
 ${stat("Expected goals", (es) => es.reduce((sum, e) => sum + (e.xg || 0), 0).toFixed(2))}
 ${stat("Box entries", (es) => es.filter((e) => e.zone === "box").length)}
 <small>Expected goals measures the quality of the chances created. Box entries count attacks into the penalty area.</small></details>
 ${feed(ev, a)}<details><summary>All events through ${timeLabel(minute).toLowerCase()}</summary>${feed(ev, a, true)}</details>`;
  return score + body;
}

function updateClock() {
  $("time").value = minute;
  $("minute").value = timeLabel(minute);
  const times = visible().flatMap((r) => r.weeks[week].decisions.map(at));
  const stops =
    panel === "Decisions" ? [...new Set(times)].sort((a, b) => a - b) : [0, 45, 60, 75, 90];
  $("stops").innerHTML = stops
    .map((t) => `<button data-time="${t}" aria-pressed="${minute === t}">${timeLabel(t)}</button>`)
    .join("");
  $("content").innerHTML = columns(matchCard);
}
function matchToolbar() {
  if (scenario)
    return `<div class="row"><h1>Fulham vs Brentford</h1><select id="case" aria-label="Scenario">${data.cases.map((c, i) => option(cases[c.name], i, data.cases.indexOf(scenario))).join("")}</select></div>`;
  return `<div class="row"><button class="link" id="back">← Back to ${page.toLowerCase()}</button>
 <div class="row">${selectWeek()}<select id="game" aria-label="Fixture">${weeks()
   [week].games.map((a, i) => option(fixture(a), i, game))
   .join("")}</select></div></div>`;
}
function render() {
  $("hero").hidden = matchOpen;
  $("clock").hidden = !matchOpen;
  $("comparison").hidden = runs.length === 1;
  $("toolbar").innerHTML = matchOpen ? matchToolbar() : "";
  $("context").innerHTML = !matchOpen || scenario ? comparison() : "";
  if (!matchOpen && data.pair?.exclusion) {
    $("context").insertAdjacentHTML(
      "afterbegin",
      `<p class="summary"><b>Unscored run.</b> ${esc(data.pair.exclusion)}</p>`,
    );
  }
  $("tabs").innerHTML = matchOpen
    ? buttons(
        game ? ["Highlights", "Lineups"] : ["Highlights", "Decisions", "Lineups"],
        panel,
        "panel",
      )
    : buttons(["Overview", "Matches", "Table", "Club"], page, "page");
  if (matchOpen) {
    if (!game && visible().length === 1)
      $("context").innerHTML =
        `<p class="caption">${clubName(club)} managed by ${label(runs[0])}</p>`;
    updateClock();
    return;
  }
  seasonHeader();
  if (page === "Overview")
    $("content").innerHTML = `<div class="overview">${chart()}${results(true)}</div>`;
  else if (page === "Matches") $("content").innerHTML = results(false);
  else
    $("content").innerHTML =
      `<div class="row section-title"><h2>${page === "Table" ? "League standings" : "Club news"}</h2>${selectWeek()}</div>` +
      columns(page === "Table" ? table : squad);
}
function openMatch(i, j = 0) {
  if (!matchOpen) returnScroll = window.scrollY;
  week = i;
  game = j;
  matchOpen = true;
  minute = scenario ? at(weeks()[0].decisions[0]) : 90;
  panel = scenario ? "Decisions" : "Highlights";
  render();
  window.scrollTo(0, 0);
}
function selectCase(i) {
  scenario = data.cases[i];
  runs = scenario.runs;
  club = "FUL";
  openMatch(0);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if (b.id === "about") return about();
  if (b.id === "back") {
    matchOpen = false;
    render();
    window.scrollTo(0, returnScroll);
    return;
  }
  if ("open" in d) return openMatch(+d.open);
  if ("league" in d) return openMatch(week, 1);
  if ("time" in d) {
    minute = +d.time;
    updateClock();
    return;
  }
  if (d.page) {
    page = d.page;
    week = weeks().length - 1;
  } else if (d.metric) metric = d.metric === "Position" ? "rank" : "pts";
  else if (d.panel) {
    panel = d.panel;
    if (panel === "Decisions" && minute === 90) minute = at(weeks()[week].decisions[0]);
  } else return;
  render();
});
document.addEventListener("change", (e) => {
  const el = e.target;
  if (el.id === "case") return selectCase(+el.value);
  if (el.id === "week") {
    week = +el.value;
    if (matchOpen) return openMatch(week);
  } else if (el.id === "game") return openMatch(week, +el.value);
  else if (el.id !== "compare") return;
  render();
});
$("time").oninput = (e) => {
  minute = +e.target.value;
  updateClock();
};
async function init() {
  const bytes = Uint8Array.from(atob("__BUNDLE__"), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  data = await new Response(stream).json();
  if (data.cases) return selectCase(0);
  runs = data.runs;
  club = runs[0].settings.club;
  week = weeks().length - 1;
  render();
}
init().catch((e) => {
  console.error(e);
  $("content").textContent =
    "Could not open this replay. Use a current browser with gzip decompression support.";
});
