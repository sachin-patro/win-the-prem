// A season may be a single match, an unpaired run or a benchmark pair.

const score = (w) => (us(w.game) ? w.game.score.slice().reverse() : w.game.score);
const result = (w) => {
  const [a, b] = score(w);
  return a > b ? "W" : a < b ? "L" : "D";
};
const chip = (w) => `<span class="result ${result(w)}">${result(w)}</span>`;
const teamName = (code) => `<span class="wideclub">${clubName(code)}</span><span class="shortclub">${esc(code)}</span>`;
const seasonLabel = () => (run.settings.roster === "2026-27" ? "2026–27" : "Simulated squads");
const playSeason = () => btn("begin", ic("play", 14) + "Replay season", "mainbtn");
const pageTop = (title, aside = "") => `<div class="between top"><h1>${title}</h1>${aside}</div>`;

function summary() {
  const r = weeks.at(-1).row;
  const gap = data.baseline ? r.pts - data.baseline.at(-1).pts : 0;
  const comparison =
    gap === 0 ? "Level with the baseline" : count(Math.abs(gap), "point") + (gap > 0 ? " ahead of" : " behind") + " the baseline";
  return `<div class="seasonid">
 <div class="flex identity">${crest(club, 88)}<div><div class="label">Premier League &nbsp; / &nbsp; ${seasonLabel()}</div>
 <h1>${clubName(club)}</h1><div class="by">Managed by <b>${manager()}</b></div></div></div>
 <div class="finish"><div class="rank">${ordinal(r.rank)} <span>·</span> ${r.pts} pts</div>
 <div>${count(r.w, "win")}, ${count(r.d, "draw")}, ${r.l} ${r.l === 1 ? "loss" : "losses"}</div>
 <small>${data.baseline ? comparison : weeks.length + (weeks.length === 1 ? " match" : " matches") + " played"}</small></div>
 <div class="starter">${playSeason()}</div></div>`;
}

function graph() {
  const points = state.chart === 1;
  const top = points
    ? Math.max(weeks.at(-1).row.pts, data.baseline?.at(-1).pts || 0, 1)
    : Math.max(...weeks.map((w) => w.row.rank));
  const interval = points
    ? top > 20
      ? Math.ceil(top / 20) * 5
      : Math.max(1, Math.ceil(top / 4))
    : Math.max(1, Math.ceil((top - 1) / 4));
  const ticks = Array.from({ length: 5 }, (_, i) =>
    points ? (4 - i) * interval : Math.min(weeks[0].table.length, 1 + i * interval),
  );
  const x = (i) => ((i + 0.5) * 1000) / weeks.length;
  const y = (n) => 8 + (84 * (n - ticks[0])) / (ticks.at(-1) - ticks[0]);
  const line = (rows) => rows.map((r, i) => [x(i), y(points ? r.pts : r.rank)].join(",")).join(" ");
  const rows = weeks.map((w) => w.row);
  const index = state.selected;
  const pinY = y(points ? rows[index].pts : rows[index].rank);
  const compare = points && data.baseline;
  const picks = weeks.map((w, i) => {
    const label = `Week ${i + 1} · ${data.clubs[club]} ${score(w).join(" to ")} v ${data.clubs[w.op]} · ${ordinal(w.row.rank)}`;
    const tick = i === 0 || i === weeks.length - 1 || (i + 1) % 5 === 0;
    return btn("choose-" + i, chip(w) + "<i>" + (tick ? i + 1 : "") + "</i>", "", label, 'aria-pressed="' + (i === index) + '"');
  });
  return `<div class="charthead between"><h2>Season record</h2>${seg("graph", ["Position", "Points"], state.chart)}</div>
 ${compare ? '<div class="sub">' + clubName(club) + " &nbsp; ━ &nbsp;&nbsp; Baseline &nbsp; ┄</div>" : ""}
 <div class="stripzone"><div class="graph">
 ${ticks.map((n) => `<span class="axis" style="top:${y(n)}%">${points ? n : ordinal(n)}</span>`).join("")}
 <svg aria-hidden="true" viewBox="0 0 1000 100" preserveAspectRatio="none">
 ${ticks.map((n) => `<path d="M0 ${y(n)}H1000" stroke="var(--line)" stroke-dasharray="3 4"/>`).join("")}
 ${compare ? `<polyline fill="none" points="${line(data.baseline)}" stroke="var(--soft)" stroke-width="1.5" stroke-dasharray="5 4"/>` : ""}
 <polyline stroke="var(--blue)" stroke-linejoin="round" fill="none" stroke-width="2" vector-effect="non-scaling-stroke" points="${line(rows)}"/>
 <path d="M${x(index)} ${pinY}V100" stroke="var(--ink)" stroke-dasharray="2 3" vector-effect="non-scaling-stroke"/></svg>
 <span class="pin" style="left:${x(index) / 10}%;top:${pinY}%"></span>
 <div class="strips" style="grid-template-columns:repeat(${weeks.length},minmax(0,1fr))">${picks.join("")}</div></div></div>`;
}
function selected() {
  const i = state.selected,
    w = weeks[i];
  const goals = w.feed.filter((e) => e.kind === "goal");
  const scorers = (team) =>
    goals
      .filter((e) => e.team === team)
      .map((e) => btn("open-" + i + "-" + e.minute, anyone(w.game, e.player) + " " + e.minute + "′", "scorer"))
      .join("");
  const position = ordinal(w.row.rank) + " · " + w.row.pts + " pts";
  const comparison = data.baseline ? " · Baseline " + data.baseline[i].pts + " pts" : "";
  return `<section class="week-summary" aria-label="Selected match">
    <div class="between">
      <div class="group weekbtn">
        ${btn("choose-" + (i - 1), ic("left"), "", "Previous week", i === 0 ? "disabled" : "")}
        <h2>Matchweek ${w.n}</h2>
        ${btn("choose-" + (i + 1), ic("right"), "", "Next week", i === weeks.length - 1 ? "disabled" : "")}
      </div>
      ${btn("open-" + i, "Replay match " + ic("arrow"), "link")}
    </div>
    <div aria-live="polite">
      <div class="scoreboard">${scoreboard(w, FT)}</div>
      ${goals.length ? `<div class="scorers"><div>${scorers(us(w.game))}</div>${ic("ball", 15)}<div>${scorers(1 - us(w.game))}</div></div>` : ""}
      <p class="week-standing">${position}${comparison}</p>
    </div>
  </section>`;
}
function table(i, full = false) {
  const w = weeks[i],
    start = full ? 0 : Math.max(0, Math.min(w.table.findIndex((r) => r.club === club) - 6, w.table.length - 12));
  const columns = full ? ["W", "D", "L", "GF", "GA"] : [];
  return `<div class="tbl"><div class="between headrow"><h2>${i === weeks.length - 1 ? "League table" : "Table · MW " + (i + 1)}</h2>
 ${full ? "" : btn("table-" + i, "All " + w.table.length + " " + ic("arrow", 14), "link")}</div>
 <table><thead><tr>${["#", "Club", ...columns, "GD", "Pts"].map((c) => "<th>" + c + "</th>").join("")}</tr></thead>
 <tbody>${w.table
   .slice(start, full ? undefined : start + 12)
   .map(
     (r) => `<tr class="${r.club === club ? "us" : ""}"><td>${r.rank}</td>
 <td><div class="flex">${crest(r.club)}${teamName(r.club)}</div></td>${columns.map((c) => "<td>" + r[c.toLowerCase()] + "</td>").join("")}
 <td>${signed(r.gd)}</td><td>${r.pts}</td></tr>`,
   )
   .join("")}</tbody></table></div>`;
}

function overview() {
  const coverage = data.pair?.coverage,
    diag = data.pair?.diagnostics;
  const status = data.pair
    ? data.pair.delta == null
      ? "Unscored season."
      : "Benchmark score " + signed(data.pair.delta) + "."
    : "Single run.";
  const assigned = coverage?.assigned ?? diag?.assigned_decisions;
  const accepted = coverage?.accepted ?? diag?.accepted_decisions;
  return `<div class="wrap">${summary()}<div class="duo"><div class="col">${graph()}${selected()}</div><div class="rail">${table(state.selected)}</div></div>
 <div class="between notefoot"><span>${status} ${assigned && !run.rules ? accepted + " of " + assigned + " assigned decisions accepted. " : ""}${btn("run", "View details")}</span>
 ${btn("fixtures", "All fixtures (" + weeks.length + ") " + ic("arrow", 14), "link")}</div></div>`;
}
const picker = (i, key = "week") =>
  `<select class="select" data-change="${key}" aria-label="Matchweek">${weeks.map((w, j) => `<option value="${j}" ${i === j ? "selected" : ""}>Matchweek ${j + 1} · ${esc(w.op)} (${w.home ? "H" : "A"})</option>`).join("")}</select>`;
const filters = ["All", "Won", "Drawn", "Lost"];
function fixtures() {
  const rows = weeks
    .filter((w) => !state.filter || result(w) === filters[state.filter][0])
    .map((w) =>
      btn(
        "open-" + (w.n - 1),
        `<small>MW ${w.n}</small><span class="flex clubtxt">${crest(w.op, 24)}${teamName(w.op)}</span><small>${w.home ? "H" : "A"}</small>
 <span class="score">${score(w).join("–")}</span>${chip(w)}<small>${esc(w.side.plan.formation)} · ${count(w.decisions.length, "decision")}</small>
 <span class="group in">Replay ${ic("right", 13)}</span>`,
        "fixtureRow",
      ),
    );
  return `<div class="wrap sheet">${pageTop("Fixtures", playSeason())}<div class="between headrow">${seg("filter", filters, state.filter)}<small>${esc(club)} score first</small></div>
 <div id="matches">${rows.join("") || "<p>No matching results.</p>"}</div></div>`;
}
function squad() {
  const w = weeks[state.roster],
    stats = new Map();
  for (const g of weeks.slice(0, w.n)) {
    for (const id of g.side.xi) {
      if (!stats.has(id)) stats.set(id, { starts: 0, goals: 0 });
      stats.get(id).starts++;
    }
    for (const e of g.feed.filter((e) => e.kind === "goal" && e.team === us(g.game))) {
      if (!stats.has(e.player)) stats.set(e.player, { starts: 0, goals: 0 });
      stats.get(e.player).goals++;
    }
  }
  const d = w.decisions.find(kickingOff),
    squad = d.observation.squad.slice();
  if (d.action.sign) squad.push(person(known(d), d.action.sign));
  const purchases = run.transfers.flatMap((t) => t.deals).filter((t) => t.kind === "buy" && t.week <= w.n);
  const rows = squad
    .map((p) => {
      const id = canonical(p.id);
      const deal = purchases.find((t) => t.id === id);
      return { ...p, ...(stats.get(id) || { starts: 0, goals: 0 }), deal };
    })
    .sort((a, b) => "GDMF".indexOf(a.role) - "GDMF".indexOf(b.role) || b.starts - a.starts);
  return `<div class="wrap sheet">${pageTop(clubName(club) + " squad", picker(state.roster, "roster"))}
 <div class="between headrow"><h3>Before ${clubName(w.op)}</h3>${btn("open-" + state.roster, "View lineup " + ic("arrow", 14), "link")}</div>
 <p class="sub">Fitness at kickoff · Starts and goals through matchweek ${w.n}</p>
 <table class="roster"><thead><tr><th>Pos</th><th>Player</th><th>Fit</th><th>Starts</th><th>Goals</th></tr></thead>
 <tbody>${rows
   .map(
     (p) => `<tr><td>${esc(p.role)}</td><td>${esc(p.name)} ${p.deal ? btn("transfers", money(p.deal.fee) + " ↗", "link") : ""}</td>
 <td class="${p.fit < 65 || p.out ? "down" : ""}">${p.out ? "Out" : fitness(p)}</td><td>${p.starts}</td><td>${p.goals}</td></tr>`,
   )
   .join("")}</tbody></table></div>`;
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
