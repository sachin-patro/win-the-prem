const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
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
const clubName = (code) => esc(data.clubs[code] || code);
const manager = () =>
  esc(managers[run.manager] || (run.label || run.manager).replace(/^openai\/gpt-(\d+(?:\.\d+)?)-?/, "GPT-$1 ").trim());
const us = (g) => (g.away === club ? 1 : 0);
const opponent = (g) => (us(g) ? g.home : g.away);
const anyone = (g, id) => esc(g.starting[0].names?.[id] || g.starting[1].names?.[id] || id);
const surname = (name) => name.match(/ ((?:van|de|dos|da|el|le) \S+)$/i)?.[1] || name.split(" ").at(-1);
const at = (d) => d.observation.minute || 0;
const trading = (d) => d.observation.phase === "window";
const kickingOff = (d) => d.observation.phase === "prematch";

// Look up player numbers in the observation for this decision.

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
function changed(d) {
  const a = d.action;
  const old = d.observation.plan;
  const keys = Object.keys(tactics).filter((k) => a[k] != null && (!old || a[k] !== old[k]));
  return { old, keys, subs: a.subs || [], moved: a.slots };
}
const money = (n) => (n == null ? "—" : `£${esc(n)}m`);
const outcome = (r) => {
  const name = `<b>${esc(r.name)}</b>`;
  if (r.outcome === "Signed.") return `${name} signed from ${clubName(r.club)} for ${money(r.fee)}`;
  if (r.outcome === "Sold.") return `${name} sold to ${clubName(r.club)} for ${money(r.fee)}`;
  const who = r.kind === "buy" ? `${name}, ${money(r.bid)} bid to ${clubName(r.club)}` : `${name}, wanted by ${clubName(r.club)}`;
  const reply =
    r.counter == null ? "" : r.kind === "buy" ? ` It would accept ${money(r.counter)}.` : ` It now offers ${money(r.counter)}.`;
  return `${who}: ${lower(esc(r.outcome))}${reply}`;
};
const outcomes = (o) => (o.window?.results || []).map((r) => `<li>${outcome(r)}</li>`).join("");
const offers = (o) => (o.window?.offers || []).map((x) => `${clubName(x.club)} offer ${money(x.offer)} for ${esc(x.name)}`);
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
const edits = (visit) => (visit ? visit.before !== visit.after : false);
const roles = { G: "Goalkeeper", D: "Defender", M: "Midfielder", F: "Forward" };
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
    return talks.length
      ? `<details><summary>${name} (${talks.length})</summary><ul class="missed">${talks.map(missedRow).join("")}</ul></details>`
      : "";
  };
  const balance =
    w.before == null || w.after == null ? "" : `<p class="soft">Budget ${money(w.before)} before, ${money(w.after)} after</p>`;
  const quiet = !w.entered
    ? "The manager stayed out of the market."
    : w.deals.length
      ? ""
      : "The manager entered the market but no deal went through.";
  return `<section class="window"><header><div><h2>Before match ${w.week}</h2>${balance}</div><a href="#match-${w.week}-window">See its decisions</a></header>
  ${quiet ? `<p class="none">${quiet}</p>` : ""}${group("buy", "Signed")}${group("sell", "Sold")}
  ${w.entered ? missed("buy", "Bids that failed") + missed("sell", "Offers that didn’t lead to a sale") : ""}</section>`;
}
function transfersPage() {
  const deals = run.transfers.flatMap((w) => w.deals);
  const total = (kind) => {
    const made = deals.filter((d) => d.kind === kind);
    return `${made.length} for ${money(made.reduce((sum, d) => sum + d.fee, 0))}`;
  };
  return `<div class="wrap sheet transfers"><h1>Transfers</h1>
  <dl class="facts"><div><dt>Signed</dt><dd>${total("buy")}</dd></div><div><dt>Sold</dt><dd>${total("sell")}</dd></div></dl>
  ${run.transfers.map(windowSection).join("")}</div>`;
}

// Match

const fact = (name, text) => (text ? `<div><dt>${name}</dt><dd>${text}</dd></div>` : "");
const plan = (p) => `${esc(p.formation)}, ${words.press[p.press]}, ${words.route[p.route]}`;
const spots = {
  GK: [50, 90],
  LB: [12, 70],
  LCB: [37, 73],
  RCB: [63, 73],
  RB: [88, 70],
  LM: [12, 42],
  LCM: [32, 47],
  CDM: [50, 54],
  CAM: [50, 35],
  RCM: [68, 47],
  RM: [88, 42],
  LW: [16, 20],
  LS: [36, 15],
  ST: [50, 13],
  RS: [64, 15],
  RW: [84, 20],
};
function pitch(players, fresh = new Set()) {
  const rows = { G: 90, D: 71, M: 44, F: 16 };
  const lines = {};
  players.forEach((p) => spots[p.slot] || (lines[p.role] ||= []).push(p));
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
  if (q.op === "report")
    return q.week ? `Looked up the report from match ${esc(q.week)}` : `Looked up the last meeting with ${clubName(q.opponent)}`;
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
    parts.push(
      `<div class="thought ${bad ? "bad" : ""}">${text ? `<p>${esc(text)}</p>` : ""}${did ? `<p class="did">${did}</p>` : ""}</div>`,
    );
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
  if (s.d?.note && !delegated(s) && s.d.reason)
    parts.push(`<div class="thought"><p>${esc(s.d.note)}</p><p class="did">Note left for its next turn</p></div>`);
  const silent = !replies.some((r) => r.reasoning);
  return (
    parts.join("") +
    (silent
      ? `<p class="soft">${replies.length ? "This model didn’t share its reasoning." : "This run didn’t save the agent’s reasoning."}</p>`
      : "")
  );
}
// A line diff, using the longest common subsequence.
function diff(a, b) {
  const [x, y] = [a, b].map((t) => (t ? t.replace(/\n$/, "").split("\n") : []));
  const size = Array.from({ length: x.length + 1 }, () => new Uint32Array(y.length + 1));
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--)
      size[i][j] = x[i] === y[j] ? size[i + 1][j + 1] + 1 : Math.max(size[i + 1][j], size[i][j + 1]);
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
// Show the actual bids, substitutions and tactical changes beneath the headline.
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
  const c = changed(d);
  const name = (id) => {
    const p = person(people, id);
    return `${esc(surname(p.name))}${p.fit != null ? ` <span class="soft">${Math.round(p.fit)}%</span>` : ""}`;
  };
  const items = c.subs.map(([off, on]) => `<b>${name(on)}</b> on for ${name(off)}`);

  for (const k of c.keys)
    if (c.old?.[k] != null)
      items.push(`${tactics[k][1](d.action[k])} <span class="soft">before: ${lower(tactics[k][1](c.old[k]))}</span>`);
  if (c.moved)
    items.push(
      Object.entries(d.action.slots)
        .filter(([, id]) => id)
        .map(([slot, id]) => `${esc(slot)} ${name(id)}`)
        .join(", "),
    );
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
  return `${pitch(
    d.action.xi.map((id) => ({ role: "M", ...person(people, id), id, slot: slots[id] })),
    fresh,
  )}
  <p class="key">Numbers show fitness in percent. ${fresh.size ? `<span><i class="moved"></i>New to the lineup: ${fresh.size}</span>` : ""}</p>`;
}
const raw = (name, value) =>
  `<h4>${name}</h4><pre tabindex="0">${esc(typeof value === "string" ? value : JSON.stringify(value, null, 2))}</pre>`;
function exact(s) {
  const replies = s.visit?.replies || [];
  const looked = (s.visit?.events || []).filter((e) => ["report", "read", "search"].includes(e.request?.op));
  return `${s.review ? "" : raw("Exact input", s.d.observation)}
  ${replies.length ? raw("Raw answers", replies.map((r) => r.answer).join("\n\n")) : s.review ? "" : raw("Action", s.d.action)}
  ${
    looked.length
      ? raw(
          "What it looked up",
          looked.map((e) => e.result),
        )
      : ""
  }`;
}

// Details stay closed until asked for, one at a time per decision.
const panels = {
  saw: ["What it saw", (s) => !s.review, situation],
  after: ["What happened next", (s) => !s.review, aftermath],
  reasoning: ["Full reasoning", (s) => !delegated(s) && (s.visit || s.rejected || s.d?.note), reasoning],
  lineup: ["Lineup", (s) => !s.review && kickingOff(s.d), lineup],
  notebook: ["Notebook", (s) => s.visit, book],
  raw: ["Raw data", () => true, exact],
};
// In some runs the agent only decides before kickoff and fixed rules play the match.
const delegated = (s) => s.d?.fallback || (!run.rules && s.d?.source === "adaptive");

// Use the accepted action for the headline. Notes can describe an earlier intention.
function decisionTitle(d) {
  if (trading(d)) return tradeTitle(d);
  const a = d.action;
  const people = known(d);
  const short = (id) => surname(person(people, id).name);
  if (kickingOff(d)) {
    const signing = a.sign ? short(a.sign) + " signs for " + money(person(people, a.sign).fee) + " · " : "";
    return signing + a.formation + " · " + words.press[a.press];
  }
  const { subs, keys, moved } = changed(d);
  const parts = keys.map((k) => tactics[k][1](a[k]));
  if (subs.length === 1) parts.unshift(short(subs[0][1]) + " on for " + short(subs[0][0]));
  else if (subs.length) parts.unshift(count(subs.length, "substitution"));
  if (moved) parts.push("Positions changed");
  return parts.join(" · ") || "No changes";
}

function indexWeeks() {
  let kickoff;
  weeks.forEach((w, k) => {
    const g = w.game;
    Object.assign(w, { n: k + 1, op: opponent(g), home: !us(g), side: g.starting[us(g)], feed: buildFeed(g) });
    // Market decisions have no match minute. Keep them individually addressable
    // before minute zero without stretching the match clock.
    const rounds = w.decisions.filter(trading).length;
    w.steps = w.decisions.map((d, i) => {
      const o = d.observation;
      d.errors ||= [];
      for (const p of [...(o.squad || []), ...(o.xi || []), ...(o.bench || []), ...(o.forced || [])]) {
        p.name ||= g.starting[us(g)].names?.[canonical(p.id)] || String(p.id);
      }
      const before = kickingOff(d) ? kickoff : undefined;
      if (kickingOff(d)) kickoff = d;
      return {
        w,
        i,
        d,
        before,
        m: trading(d) ? i - rounds : at(d),
        visit: d.notebook,
        rejected: d.errors.length,
        title: decisionTitle(d),
      };
    });
    const review = w.decisions.at(-1)?.review;
    if (review) w.steps.push({ w, i: w.steps.length, m: FT, visit: review, title: "Full-time review", review: true });
  });
  steps = weeks.flatMap((w) => w.steps);
}
function aftermath(s) {
  const w = s.w,
    next = w.steps[s.i + 1],
    to = next?.m ?? FT;
  const jump = btn("next", "Go to " + minute(to).toLowerCase() + " " + ic("arrow"), "link");
  if (trading(s.d)) {
    const outcomeList = outcomes(next?.d?.observation || {});
    return (
      (outcomeList
        ? '<ul class="changes">' + outcomeList + "</ul>"
        : "<p>" + (to === 0 ? "The window closed." : "Talks continued.") + "</p>") + jump
    );
  }
  const goals = w.feed.filter((e) => e.kind === "goal" && e.minute > s.m && e.minute <= to);
  const t = us(w.game);
  return `<p><b>Until ${minute(to).toLowerCase()}</b> · Shots ${shots(w, to, t, s.m).length}–${shots(w, to, 1 - t, s.m).length} (${clubName(club)} first)</p>
 ${goals.map((e) => line(e, w)).join("") || "<p>No goals.</p>"}${jump}`;
}

function inspector(s, m) {
  const { d, w } = s;
  const a = d?.action;
  const text = note(s);
  let context = "",
    detail = "",
    label = minute(s.m);
  if (s.review) {
    context = edits(s.visit) ? "Updated the notebook" : "Left the notebook unchanged";
  } else if (trading(d)) {
    label = d.observation.window.stage === "enter" ? "Transfer window" : "Negotiations · Round " + a.round;
    context = money(d.observation.budget) + " available";
    detail = change(s);
  } else if (kickingOff(d)) {
    label = m === 0 ? "Before kickoff" : "Kickoff";
    context =
      (w.home ? "Home" : "Away") +
      " · " +
      (w.n === 1 ? "First match of the season" : ordinal(weeks[w.n - 2].row.rank) + " before kickoff");
  } else {
    const o = d.observation,
      [l, r] = o.score;
    context = `${clubName(club)} ${l === r ? "level at" : l > r ? "ahead" : "behind"} ${l}–${r} · ${count(o.subs, "sub")} ${a.subs?.length ? "before the change" : "available"}`;
    detail = change(s);
  }
  const showingPlan = !s.review && !trading(d);
  const current = showingPlan ? { ...d.observation.plan, ...a } : null;
  const gamePlan = showingPlan
    ? capital(
        [
          words.press[current.press],
          words.route[current.route],
          words.cover[current.cover],
          current.outlet ? "keep a forward up" : "everyone defends",
        ]
          .filter(Boolean)
          .join(" · "),
      )
    : "";
  const fallback = d?.fallback
    ? "The scripted manager took over after the model’s answer was rejected."
    : delegated(s)
      ? "Fixed rules managed this part of the match."
      : "";
  const buttons = Object.entries(panels)
    .filter(([, [, has]]) => has(s))
    .map(([key, [label]]) => btn("panel-" + key, label + ic("down", 13), "", "", 'aria-expanded="' + (key === state.panel) + '"'))
    .join("");
  const planDetail =
    state.panel === "saw" && gamePlan
      ? `<p class="applied"><b>Plan after this decision</b><br>${esc(current.formation)} · ${gamePlan}</p>`
      : "";
  const warning = s.rejected
    ? `<p class="bad">${s.rejected === 1 ? "Its first answer was" : "Its first " + s.rejected + " answers were"} rejected. ${esc(String(d.errors[0].error).split("\n")[0])}</p>`
    : "";
  return `<article class="decision"><div class="cue">${author(s)} · ${s.m < m ? "Last decision at " : ""}${label}</div>
 <h2>${esc(s.title)}</h2><div class="situ">${context}</div>${detail}
 ${text ? `<div class="quote"><b>Manager’s note</b><blockquote>“${esc(text)}”</blockquote></div>` : gamePlan ? `<div class="quote"><b>Game plan</b><blockquote>${gamePlan}</blockquote></div>` : ""}
 ${fallback ? '<p class="notice">' + fallback + "</p>" : ""}${warning}
 <div class="reveal">${buttons}</div>
 ${state.panel ? '<div class="detail">' + panels[state.panel][2](s) + planDetail + "</div>" : ""}</article>`;
}
