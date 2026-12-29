const paths = {
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/>',
  moon: '<path d="M20.8 14A9 9 0 0 1 10 3.2 9 9 0 1 0 20.8 14Z"/>',
  play: '<path fill="currentColor" stroke="none" d="M5 3Q5 1 7 2L22 11Q24 12 22 13L7 22Q5 23 5 21Z"/>',
  pause: '<path fill="currentColor" stroke="none" d="M5 3h5v18H5zM14 3h5v18h-5z"/>',
  left: '<path d="m15 5-7 7 7 7"/>',
  right: '<path d="m9 5 7 7-7 7"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  back: '<path d="M20 12H4m6-6-6 6 6 6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-5m0-4v.25"/>',
  ball: '<circle cx="12" cy="12" r="10"/><path fill="currentColor" d="m8 11 4-3 4 3-1.6 4h-4.8Z"/><path d="m12 8V4M8 11 4 9m12 2 4-2M9 15l-3 4m9-4 3 4"/>',
  prev: '<path d="M5 5v14m14-13L9 12l10 6z"/>',
  next: '<path d="M19 5v14M5 6l10 6-10 6z"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
};
const ic = (key, size = 16) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${paths[key]}</svg>`;
const btn = (action, content, classes = "", label = "", attributes = "") =>
  `<button type="button" data-act="${action}" class="${classes}" ${label ? `aria-label="${esc(label)}"` : ""} ${attributes}>${content}</button>`;
const seg = (key, labels, index) =>
  `<div class="seg">${labels.map((v, i) => btn(key + "-" + i, v, "", "", `aria-pressed="${index === i}"`)).join("")}</div>`;

// Keep a minute-90 incident distinct from the final whistle.
const FT = 91;
const minute = (m) => (m < 0 ? "Transfer window" : m === FT ? "Full time" : m === 0 ? "Kickoff" : m === 45 ? "Half-time" : m + "′");
const canonical = (id) => run.playerIds?.[id] ?? id;
const fitness = (p) => (p?.fit == null ? "–" : Math.round(p.fit) + "%");
const crest = (code, size = 20) =>
  data.crests[code]
    ? `<img src="${data.crests[code]}" width="${size}" height="${size}" alt="">`
    : `<span class="crest" style="--size:${size}px">${esc(code)}</span>`;
const note = (s) => (delegated(s) || run.rules ? "" : (s.d?.reason?.trim() || s.d?.note || "").trim());
const author = (s) => (s.d?.fallback ? "Scripted fallback" : delegated(s) ? "Scripted manager" : manager());
const shots = (w, m, side, start = -1) =>
  w.feed.filter((e) => e.minute <= m && e.minute > start && e.team === side && ["goal", "shot"].includes(e.kind));
const scoreAt = (w, m) =>
  [us(w.game), 1 - us(w.game)].map((t) => w.feed.filter((e) => e.kind === "goal" && e.team === t && e.minute <= m).length);
const game = () => weeks[state.week];
const stepAt = (w, m) => w.steps.findLast((s) => s.m <= m);
const stops = (w) => [...w.steps.filter((s) => !s.review).map((s) => s.m), FT];

// The journal records the shot outcome, but not a keeper ID. Track the actual
// players on each side, including emergency substitutions and dismissals.
function buildFeed(g) {
  const on = g.starting.map((t) => t.xi.slice());
  const feed = [{ minute: 0, kind: "start" }];
  for (const e of g.events) {
    const t = e.team;
    if (["red", "injury"].includes(e.kind)) on[t] = on[t].filter((id) => id !== e.player);
    if (["change", "emergency"].includes(e.kind)) {
      on[t] = e.xi;
      for (const [off, sub] of e.subs || []) feed.push({ minute: e.minute, team: t, kind: "sub", player: off, sub });
    } else if (e.kind === "shot") {
      const keepers = on[1 - t].filter((id) => g.starting[1 - t].roles[id] === "G");
      feed.push({
        ...e,
        kind: e.outcome === "goal" ? "goal" : "shot",
        keeper: e.outcome === "save" && keepers.length === 1 ? keepers[0] : null,
      });
    } else if (["red", "yellow", "injury", "knock"].includes(e.kind)) feed.push(e);
  }
  feed.push({ minute: 45, kind: "half" }, { minute: FT, kind: "end" });
  return feed.sort((a, b) => a.minute - b.minute);
}
function report(e, w) {
  const who = anyone(w.game, e.player);
  const result = () => clubName(club) + " " + scoreAt(w, e.minute).join("–") + " " + clubName(w.op);
  switch (e.kind) {
    case "shot":
      if (e.outcome === "save")
        return e.keeper ? anyone(w.game, e.keeper) + " saves " + who + "’s shot." : who + "’s shot is saved.";
      return who + (e.outcome === "block" ? "’s shot is blocked." : " misses the target.");
    case "goal":
      return `<strong>Goal! ${who} scores${e.counter ? " on the break" : ""}.</strong> ${scoreAt(w, e.minute).join("–")}`;
    case "sub":
      return anyone(w.game, e.sub) + " replaces " + who + ".";
    case "red":
      return `<strong>${who} is sent off${e.second ? " for a second yellow" : ""}.</strong>`;
    case "yellow":
      return who + " is booked.";
    case "knock":
      return who + " takes a knock.";
    case "injury":
      return who + " goes off injured.";
    case "start":
      return "Kickoff. " + clubName(w.game.home) + " host " + clubName(w.game.away) + ".";
    case "half":
      return "Half-time. " + result() + ".";
    case "end":
      return "Full time. " + result() + ".";
  }
}
function line(e, w) {
  const icon = e.team == null ? ic("ball", 15) : crest(e.team ? w.game.away : w.game.home, 17);
  const stamp = { start: "KO", end: "FT", half: "HT" }[e.kind] || e.minute + "′";
  const info =
    e.kind === "shot"
      ? `<small>${{ save: "Saved", miss: "Off target", block: "Blocked" }[e.outcome]} · ${e.xg.toFixed(2)} xG${e.counter ? " · Counterattack" : ""}</small>`
      : "";
  return btn(
    "seek-" + e.minute,
    `<span class="stampMinute">${stamp}</span>${icon}<span class="playText">${report(e, w)}${info}</span>`,
    "playLine info-" + e.kind,
  );
}
function stats(w, m) {
  const groups = [us(w.game), 1 - us(w.game)].map((s) => shots(w, m, s));
  const rows = [
    ["Shots", ...groups.map((a) => a.length)],
    ["Expected goals", ...groups.map((a) => a.reduce((v, e) => v + e.xg, 0).toFixed(2))],
    ["Goals", ...scoreAt(w, m)],
  ];
  return `<div class="tally"><div class="between label"><span>${clubName(club)}</span><span>${clubName(w.op)}</span></div>
 ${rows.map(([label, l, r]) => `<div class="statline"><b>${l}</b><span>${label}</span><b>${r}</b></div>`).join("")}</div>`;
}
function matchFeed(w, m) {
  if (m < 0)
    return `<h3>Transfer window</h3><div class="ruler"></div><p>Before match ${w.n} against ${clubName(w.op)}</p>
 <p class="situ">Budget &nbsp; ${money(stepAt(w, m).d.observation.budget)}</p>`;
  const rows = w.feed.filter((e) => e.minute <= m).reverse();
  const t = us(w.game);
  return `<div class="between feedtitle"><h3>Match feed</h3>${btn("tab-" + (state.tab === 2 ? 0 : 2), state.tab === 2 ? "Close log" : "Full log " + ic("arrow", 13), "link")}</div>
 <div class="ticker">${rows
   .slice(0, 6)
   .map((e) => line(e, w))
   .join("")}</div>
 <div class="feedstats"><span>Shots</span><b>${esc(club)} ${shots(w, m, t).length}–${shots(w, m, 1 - t).length} ${esc(w.op)}</b></div>`;
}

function scoreboard(w, m) {
  const [a, b] = scoreAt(w, m);
  const goal = w.feed.findLast((e) => e.kind === "goal" && e.minute <= m);
  function team(id, home) {
    const scored = goal && m - goal.minute < 3 && m !== FT && goal.team === Number(!home);
    const label = scored
      ? `<span class="scored">Goal · ${surname(anyone(w.game, goal.player))} ${goal.minute}′</span>`
      : home
        ? "Home"
        : "Away";
    return `<div class="flex team"><div>${teamName(id)}<small>${label}</small></div><div class="round">${crest(id, 64)}</div></div>`;
  }
  return (
    team(club, w.home) +
    `<div class="scorebox">${a}<span class="dash">–</span>${b}<small>${minute(m)}</small></div>` +
    team(w.op, !w.home)
  );
}
function marks(w, m) {
  const pos = (t) => (100 * t) / FT + "%";
  const ticks = w.steps
    .filter((s) => s.m >= 0 && !s.review)
    .map((s) => `<span class="tick ${s.m <= m ? "past" : ""}" style="left:${pos(s.m)}"></span>`);
  const goals = w.feed
    .filter((e) => e.kind === "goal" && e.minute <= m)
    .map((e, i, all) => {
      const near = i > 0 && e.minute - all[i - 1].minute < 4;
      return btn(
        "seek-" + e.minute,
        ic("ball", 13),
        "goalpin",
        e.minute + " minute goal by " + anyone(w.game, e.player),
        `style="left:${pos(e.minute)};${near ? "top:-8px" : ""}"`,
      );
    });
  return `<div class="track"><span style="width:${pos(Math.max(0, m))}"></span></div>${ticks.join("")}${goals.join("")}`;
}
function transport(w, m) {
  const end = m === FT,
    last = state.week === weeks.length - 1;
  return (
    btn(
      "prev",
      ic("prev") + '<span>Prev<span class="long"> decision</span></span>',
      "step",
      "Previous decision",
      m <= Math.min(0, stops(w)[0]) ? "disabled" : "",
    ) +
    btn("play", ic(playing ? "pause" : "play", 15), "play", playing ? "Pause playback" : end ? "Replay match" : "Play match") +
    btn(
      end ? "forward" : "next",
      '<span>Next<span class="long">' + (end ? " match" : " decision") + "</span></span>" + ic("next"),
      "step",
      end ? "Next match" : "Next decision",
      end && last ? "disabled" : "",
    )
  );
}
function clockText(m) {
  return m === FT ? "Full time" : (playing ? "Playing" : "Paused") + " · " + minute(m);
}
function arena(w, m) {
  return `<div class="arena"><div class="scoreboard">${scoreboard(w, m)}</div>
 <div class="timebar"><div class="marks">${marks(w, m)}</div>
 <input class="seek" type="range" min="0" max="${FT}" step="1" value="${Math.max(0, m)}" aria-label="Match minute" aria-valuetext="${minute(m)}">
 <span class="stamp" style="left:0">KO</span><span class="stamp" style="left:49%">HT</span><span class="stamp" style="right:0">FT</span></div>
 <div class="controls"><span class="clock">${clockText(m)}</span><div class="flex">${transport(w, m)}</div>
 <select aria-label="Playback speed" class="speed" data-change="speed">${[0.5, 1, 2, 4].map((v) => `<option ${state.speed === v ? "selected" : ""} value="${v}">${v}×</option>`).join("")}</select></div></div>`;
}

// The formation is the one actually deployed. Fitness is only observed at stops.
function tacticsBoard(w, m, s) {
  if (m < 0) {
    const o = s.d.observation;
    return `<h3>Offers &amp; negotiations</h3><ul class="changes">${
      outcomes(o) ||
      offers(o)
        .map((t) => "<li>" + t + "</li>")
        .join("") ||
      "<li>No incoming offers.</li>"
    }</ul>`;
  }
  const t = us(w.game),
    side = w.side,
    active = w.game.events.filter((e) => e.team === t && e.minute <= m);
  const latest = active.findLast((e) => e.xi) || side;
  const xi = latest.xi.filter((id) => !active.some((e) => ["red", "injury"].includes(e.kind) && e.player === id));
  const subs = active.flatMap((e) => e.subs || []);
  const bench = side.bench.filter((id) => !subs.some(([, on]) => on === id));
  const people = s ? new Map([...known(s.d)].map(([id, p]) => [canonical(id), p])) : new Map();
  const label = (id) => anyone(w.game, id);
  const positions = new Map(Object.entries(latest.slots || {}).map(([slot, id]) => [id, slot]));
  const fig = (id) => {
    const p = people.get(id),
      fit = fitness(p);
    const fresh = latest !== side && latest.minute === s?.m && latest.subs?.some(([, on]) => on === id);
    const slot = positions.get(id);
    return `<div class="person" title="${label(id)} · ${esc(slot || side.roles[id])} · ${fit}">
 <span class="marker ${p?.fit < 60 ? "low" : ""}">${fit === "–" ? esc(side.roles[id]) : fit}</span>${fresh ? "<em>↑</em>" : ""}<b>${surname(label(id))}</b></div>`;
  };
  // A position assignment can move someone out of their original line.
  const lineFor = (id) => {
    const slot = positions.get(id);
    if (!slot) return side.roles[id];
    if (slot === "GK") return "G";
    if (slot.endsWith("B")) return "D";
    return slot.endsWith("M") ? "M" : "F";
  };
  const lines = ["F", "M", "D", "G"].map(
    (role) =>
      `<div class="lineup">${xi
        .filter((id) => lineFor(id) === role)
        .map(fig)
        .join("")}</div>`,
  );
  return `<div class="between"><h3 class="group">${crest(club, 21)}${teamName(club)} <span class="sub">· ${esc(latest.plan.formation)}</span></h3>
 ${btn("bench", (state.bench ? "Hide bench" : "Bench") + " (" + bench.length + ") " + ic("down", 12), "link")}</div>
 <div class="field"><div class="grass"><div class="box"></div><div class="box"></div></div>${lines.join("")}</div>
 <div class="key"><span>${latest.slots ? "By position" : "By role"} · ${s ? "Fitness (%) at " + minute(s.m).toLowerCase() : "Starting XI"}</span><span>${5 - subs.length} subs left</span></div>
 ${state.bench ? `<div class="bench">${bench.map((id) => `<div><b>${label(id)}</b><small>${esc(side.roles[id])} · ${fitness(people.get(id))}</small></div>`).join("")}</div>` : ""}`;
}

function decisions(w, m, s) {
  const rows = w.steps
    .filter((t) => !t.review)
    .map((t) => {
      const when = t.m < 0 ? "Market" : t.m ? t.m + "′" : "KO";
      return btn(
        "step-" + t.i,
        "<span>" + when + "</span>" + esc(t.title) + (delegated(t) ? " · Scripted" : ""),
        "decisionrow " + (s === t && m !== FT ? "active" : ""),
      );
    });
  return rows.join("") + btn("seek-91", "<span>FT</span>Full time", "decisionrow " + (m === FT ? "active" : ""));
}
function fullTime(w) {
  const r = w.row,
    baseline = data.baseline?.[w.n - 1];
  const last = w.n === weeks.length;
  return `<div class="cue">Full time${r ? " · Matchweek " + w.n : ""}</div>
 <h2>${clubName(club)} ${score(w).join("–")} ${clubName(w.op)}</h2>
 ${r ? `<div class="situ">${ordinal(r.rank)} in the league · ${r.pts} points${baseline ? " · " + signed(r.pts - baseline.pts) + " vs baseline" : ""}</div>` : ""}
 ${stats(w, FT)}<div class="ruler"></div>
 ${data.cases ? '<a href="#">All situations</a>' : btn(last ? "season" : "forward", last ? "Season overview" : "Next match · " + clubName(weeks[w.n].op) + " " + ic("arrow"), "mainbtn")}
 ${w.steps.at(-1)?.review ? inspector(w.steps.at(-1), FT) : ""}`;
}
function commentary(w, m, s) {
  let main;
  if (state.tab === 1) main = decisions(w, m, s);
  else if (state.tab === 2)
    main =
      m < 0
        ? "The match hasn’t started yet."
        : stats(w, m) +
          '<div class="ruler"></div>' +
          w.feed
            .filter((e) => e.minute <= m)
            .reverse()
            .map((e) => line(e, w))
            .join("");
  else if (m === FT) main = fullTime(w);
  else main = s ? inspector(s, m) : btn("next", "Go to the decision " + ic("arrow"), "link");
  const tabs = ["Decision", "All decisions", "Match log"].map((t, i) =>
    btn("tab-" + i, t, state.tab === i ? "active" : "", "", 'aria-pressed="' + (state.tab === i) + '"'),
  );
  return `<div class="booth"><div class="switch">${tabs.join("")}</div>${main}</div>`;
}
function matchFooter(w, m) {
  if (data.cases) return "";
  const plan = w.game.events.findLast((e) => e.team === us(w.game) && e.minute <= m && e.plan)?.plan || w.side.plan;
  const i = m === FT ? state.week : state.week - 1;
  return (
    btn("before", ic("left", 14) + "Prev match", "link", "Previous match", state.week ? "" : "disabled") +
    `<small>${m < 0 ? "Transfer window" : capital(words.press[plan.press]) + " · " + capital(words.route[plan.route])}</small>` +
    btn("table-" + i, "League table " + ic("arrow", 13), "link", "League table", i < 0 ? "disabled" : "")
  );
}
function replay() {
  const w = game(),
    m = state.time,
    s = stepAt(w, Math.min(90, m));
  const nav = data.cases
    ? `<div class="between top"><a href="#">← All situations</a><b>${cases[run.name]} · One of ${run.summary.rows.length} finishes</b></div>`
    : `<div class="mnav">${btn("season", ic("back", 14) + "<span>Season</span>", "", "Season")}${picker(state.week)}
 ${btn("forward", "<span>Next match</span>" + ic("arrow", 14), "", "Next match", state.week === weeks.length - 1 ? "disabled" : "")}</div>`;
  return `<div class="wrap match"><h1 class="hidden">${clubName(club)} against ${clubName(w.op)}</h1>${nav}${arena(w, m)}
 <div class="replay"><aside class="commentary" aria-live="polite">${matchFeed(w, m)}</aside><section class="tactics">${tacticsBoard(w, m, s)}</section>
 <section class="action">${commentary(w, m, s)}</section></div><div class="between matchfoot">${matchFooter(w, m)}</div></div>`;
}
