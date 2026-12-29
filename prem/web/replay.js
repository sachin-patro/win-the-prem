// Keep navigation in the URL and playback state in the current history entry.
const root = $("content");
const find = (selector) => root.querySelector(selector);
let weeks,
  steps,
  timer,
  playing = false;
let state = {
  view: "season",
  week: 0,
  time: 0,
  tab: 0,
  panel: "",
  bench: false,
  speed: 1,
  continuous: false,
  selected: 0,
  roster: 0,
  table: 0,
  chart: 0,
  filter: 0,
};

// Keep the appearance separate from the match history. Some browsers
// disallow storage for standalone files, so switching must work without it.
const themeKey = "win-the-prem.theme";
const page = document.documentElement;
try {
  if (localStorage.getItem(themeKey) === "dark") page.style.colorScheme = "dark";
} catch {}

function themeButton() {
  const dark = page.style.colorScheme === "dark";
  const label = dark ? "Light mode" : "Dark mode";
  return btn("theme", ic(dark ? "sun" : "moon", 17) + `<span>${label}</span>`, "theme", label, `title="${label}"`);
}

function switchTheme() {
  page.style.colorScheme = page.style.colorScheme === "dark" ? "light" : "dark";
  try {
    localStorage.setItem(themeKey, page.style.colorScheme);
  } catch {}
  find(".theme").outerHTML = themeButton();
  find(".theme").focus({ preventScroll: true });
}

function header() {
  if (data.cases)
    return `<div class="wrap"><div class="mast situations">${btn("cases", "Win the Prem", "logo")}${themeButton()}</div></div>`;
  const links = [
    ["season", "Season"],
    ["fixtures", "Fixtures"],
    ["squad", "Squad"],
  ];
  if (run.transfers.length) links.push(["transfers", "Transfers"]);
  links.push(["match", "Replay"]);
  return `<div class="wrap"><div class="mast">${btn("season", "Win the Prem", "logo")}
 <nav>${links.map(([key, t]) => btn(key, t, state.view === key ? "active" : "", "", state.view === key ? 'aria-current="page"' : "")).join("")}</nav>
 <div class="tools group">${btn("run", "Run details " + ic("info", 14), "meta", "Run details")}${themeButton()}</div></div></div>`;
}
function casesPage() {
  const c = data.cases[0],
    n = c.summary.rows.length;
  return `<div class="wrap sheet cases"><h1>Match situations</h1>
 <p>${manager()} makes one decision mid-match. Each match is then finished ${n} times with that decision and ${n} times without it.</p>
 <div class="case"><b>Average points</b><span>With</span><span>Without</span></div>
 ${data.cases
   .map((c, i) => {
     const [a, b] = c.summary.means.points;
     return `<a class="case" href="#case-${i + 1}"><span>${cases[c.name]}</span><b>${a.toFixed(2)}</b><span>${b.toFixed(2)}</span></a>`;
   })
   .join("")}</div>`;
}
function runDetails() {
  return `<div class="wrap sheet">${pageTop("Run details", btn("season", "Back to season", "outline"))}
 <h3>${manager()} · ${clubName(club)} · ${seasonLabel()}</h3>${health()}
 ${data.baseline ? `<p>${weeks.at(-1).row.pts} points · ${data.baseline.at(-1).pts} for the baseline manager.</p>` : ""}
 ${run.rules ? "<p>This manager follows fixed rules.</p>" : "<p>Decision headlines describe the action taken. The manager’s words come from the recorded reason or, when absent, its saved note.</p>"}
 ${steps.some(delegated) ? "<p>Scripted decisions are labelled in the replay.</p>" : ""}</div>`;
}
const pages = {
  season: overview,
  fixtures,
  squad,
  transfers: transfersPage,
  run: runDetails,
  match: replay,
  cases: casesPage,
  table: () =>
    `<div class="wrap sheet">${pageTop("League standings", btn("return", ic("back") + "Back", "outline"))}${table(state.table, true)}</div>`,
};

// Keep the native range and speed picker mounted while the clock is moving.
const previousHTML = new WeakMap();
function updateMatch() {
  const w = game(),
    m = state.time,
    s = stepAt(w, Math.min(m, 90));
  const update = (selector, html) => {
    const el = find(selector);
    // Compare the source, not browser-normalized markup, so an uneventful
    // minute doesn't restart the feed animation or replace a focused button.
    if (previousHTML.get(el) !== html) {
      el.innerHTML = html;
      previousHTML.set(el, html);
    }
  };
  update(".scoreboard", scoreboard(w, m));
  update(".marks", marks(w, m));
  update(".clock", clockText(m));
  update(".controls .flex", transport(w, m));
  const cursor = find(".seek");
  cursor.value = Math.max(0, m);
  cursor.setAttribute("aria-valuetext", minute(m));
  update(".commentary", matchFeed(w, m));
  update(".tactics", tacticsBoard(w, m, s));
  update(".action", commentary(w, m, s));
  update(".matchfoot", matchFooter(w, m));
}
function render(tick = false) {
  const active = document.activeElement;
  const { act, change } = active?.dataset || {};
  if (tick && find(".seek") && state.view === "match") updateMatch();
  else root.innerHTML = header() + pages[state.view]();
  if (active && !active.isConnected) {
    const next = act ? find('[data-act="' + act + '"]') : change ? find('[data-change="' + change + '"]') : null;
    next?.focus({ preventScroll: true });
  }
}
function stop() {
  clearTimeout(timer);
  playing = false;
}
function seek(time) {
  Object.assign(state, { time, tab: 0, panel: "" });
}
function openMatch(week, time = 0, continuous = false) {
  Object.assign(state, { view: "match", week, bench: false, continuous });
  seek(time);
}
function schedule() {
  clearTimeout(timer);
  if (!playing) return;
  const w = game(),
    m = state.time;
  if (m === FT && (!state.continuous || state.week === weeks.length - 1)) {
    stop();
    render(true);
    return;
  }
  const events = w.feed.filter((e) => e.minute === m);
  const major = events.some((e) => ["goal", "red"].includes(e.kind));
  const delay = stops(w).includes(m) ? (m === 0 ? 2200 : 4300) : major ? 2500 : events.length ? 1350 : 230;
  timer = setTimeout(() => {
    if (m === FT) {
      const next = state.week + 1;
      openMatch(next, weeks[next].steps[0].m, true);
      history.replaceState(null, "", "#match-" + (next + 1));
      render();
    } else {
      state.time++;
      state.panel = "";
      render(true);
    }
    schedule();
  }, delay / state.speed);
}

function loadRoute() {
  const [, kind, id, market] = location.hash.match(/^#(match|case)-(\d+)(-window)?$/) || [];
  const i = Number(id) - 1;
  if (data.cases) {
    run = data.cases[i] || data.cases[0];
    weeks = run.weeks;
    indexWeeks();
    if (kind === "case" && data.cases[i]) openMatch(0, weeks[0].steps[0].m);
    else state.view = "cases";
  } else if (kind === "match" && weeks[i]) openMatch(i, market ? weeks[i].steps[0].m : 0);
  else {
    const key = location.hash.slice(1);
    state.view = ["season", "fixtures", "squad", "run", "transfers"].includes(key) ? key : "season";
  }
}
function route() {
  return state.view === "match" ? "#match-" + (state.week + 1) : "#" + state.view;
}
function remember() {
  history.replaceState({ state, y: scrollY }, "");
}
function restore() {
  stop();
  loadRoute();
  if (history.state?.state) state = history.state.state;
  render();
  root.focus({ preventScroll: true });
  scrollTo(0, history.state?.y || 0);
}
function act(key) {
  if (key === "theme") return switchTheme();
  const [k, x, y] = key.split("-"),
    i = Number(x);
  const old = state.view,
    week = state.week,
    w = game(),
    running = playing;
  stop();
  const nav = Object.hasOwn(pages, k) || ["open", "forward", "before", "begin"].includes(k);
  if (nav) remember();
  if (k === "return") {
    history.back();
    return;
  }
  if (k === "choose") state.selected = i;
  else if (k === "filter" || k === "graph") state[k === "graph" ? "chart" : "filter"] = i;
  else if (k === "table") {
    state.table = i;
    state.view = "table";
  } else if (k === "open") openMatch(i, Number(y ?? 0));
  else if (k === "begin") {
    openMatch(0, weeks[0].steps[0].m, true);
    playing = true;
  } else if (k === "forward" || k === "before") openMatch(week + (k === "forward" ? 1 : -1));
  else if (k === "play") {
    if (!running) {
      if (state.time === FT) seek(0);
      playing = true;
      state.panel = "";
    }
  } else if (k === "step") seek(w.steps[i].m);
  else if (k === "seek") seek(i);
  else if (k === "next" || k === "prev") {
    const t = state.time;
    seek(k === "next" ? (stops(w).find((v) => v > t) ?? FT) : (stops(w).findLast((v) => v < t) ?? 0));
  } else if (k === "tab") {
    state.tab = i;
    state.panel = "";
  } else if (k === "bench") state.bench = !state.bench;
  else if (k === "panel") state.panel = state.panel === x ? "" : x;
  else if (Object.hasOwn(pages, k)) {
    if (k === "squad") state.roster = old === "match" ? week : state.selected;
    if (k === "season" && old === "match") state.selected = week;
    state.view = k;
  }
  if (nav && route() !== location.hash) history.pushState(null, "", route());
  render(!nav && old === "match");
  if (nav) {
    root.focus({ preventScroll: true });
    scrollTo(0, 0);
  } else if (k === "tab" && i === 2 && root.clientWidth <= 700) find(".booth").scrollIntoView({ block: "start" });
  else if (k === "seek" || k === "step") scrollTo(0, 0);
  if (state.panel === "notebook" && state.view === "match") {
    const edit = find(".book .add,.book .cut");
    if (edit) edit.parentElement.scrollTop = edit.offsetTop - edit.parentElement.offsetTop - 60;
  }
  schedule();
}
root.addEventListener("click", (e) => {
  if (e.target.closest('a[href^="#"]')) remember();
  const b = e.target.closest("button[data-act]");
  if (b && !b.disabled) act(b.dataset.act);
});
root.addEventListener("input", (e) => {
  if (e.target.classList.contains("seek")) {
    stop();
    seek(Number(e.target.value));
    render(true);
  }
});
root.addEventListener("change", (e) => {
  const key = e.target.dataset.change,
    i = Number(e.target.value);
  if (key === "speed") {
    state.speed = i;
    schedule();
  }
  if (key === "week") act("open-" + i);
  if (key === "roster") {
    state.roster = i;
    render();
  }
});
document.addEventListener("keydown", (e) => {
  if (state.view !== "match" || e.altKey || e.ctrlKey || e.metaKey || e.target.closest("input,select,textarea,pre,.scroll")) return;
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    e.preventDefault();
    act(e.key === "ArrowRight" ? "next" : "prev");
  }
  if (e.code === "Space" && !e.target.closest("button,a")) {
    e.preventDefault();
    act("play");
  }
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden && playing) {
    stop();
    render(true);
  }
});

async function init() {
  const bytes = Uint8Array.from(atob("__BUNDLE__"), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  data = await new Response(stream).json();
  for (const [code, svg] of Object.entries(data.crests)) data.crests[code] = "data:image/svg+xml," + encodeURIComponent(svg);
  if (data.cases) {
    for (const c of data.cases)
      Object.assign(c, {
        label: c.summary.manager,
        manager: c.summary.manager,
        rules: ["strongest", "adaptive"].includes(c.summary.manager),
      });
    run = data.cases[0];
    club = "FUL";
  } else {
    run = data.run;
    club = run.settings.club;
    weeks = run.weeks;
    indexWeeks();
    state.selected = state.roster = weeks.length - 1;
  }
  history.scrollRestoration = "manual";
  addEventListener("popstate", restore);
  loadRoute();
  render();
}
init().catch((e) => {
  console.error(e);
  $("content").textContent = "Could not open this replay. Use a current browser with gzip decompression support.";
});
