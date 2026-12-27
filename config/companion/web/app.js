// The page: the bar at the top (← home in an app's view, the computer in the middle, at it or away, the usage's icon
// and the side panel's button, #4201), a new version's pill over it and the theme's colours. What needs you and what works is the Sessions card's
// (home.js, #4189); Inbox and its unread count are a card of the home's too (#4200).
// The home, the tiles, dictation and actions are their own files; each listens to the state.
import { connect, esc, store, subscribe } from "./api.js";
import "./sessions.js";
import "./snapshot.js";
import "./dictate.js";
import "./actions.js";
import "./mic.js";
import "./tasks.js";
import "./card.js";
import { needCount } from "./home.js";
import "./askfab.js";
import { editing, onEditing } from "./homeedit.js";
import { icon } from "./icons.js";
import { openUsage } from "./usage.js";
import { onSide, sideShown, toggleSide } from "./sidepanel.js";
import { presenceButton, togglePresence } from "./presence.js";
import "./viewhead.js";
import { barBack } from "./viewbar.js";
import { appInfo, keptState } from "./off.js";
import { setRegion } from "./region.js";
import "./totop.js";
import { beforeReload } from "./notepage.js";
import { reloadPage } from "./reload.js";
import { cover } from "./front.js";

const top = document.querySelector(".top");
// The page files' version (webfiles.py) this page was loaded with: in the app, its copy's (off.js), as the computer's
// may be newer; in a browser, the first state's
let loadedWeb = (await appInfo())?.web || null;
let computerWeb = null;               // the computer's, from the last state
top.addEventListener("click", e => {
  if (e.target.closest(".home-btn")) barBack();      // out of the view on top, else home (viewbar.js)
  if (e.target.closest(".usage-btn")) openUsage();
  if (e.target.closest(".side-btn")) toggleSide();
  // The Nightdrive badge has the connection's dot, the page's only one (#5879). In Nightdrive's iOS app (bridge 3) it opens the app's computers and Hub (protocol.md › The app)
  if (e.target.closest(".brand") && window.nightdrive?.settings) { cover(); window.nightdrive.settings(); }
  const p = e.target.closest(".presence");
  if (p) togglePresence(p);
});
// A new version's pill: at the top centre over every view, not in the bar, which a phone's views hide and whose
// buttons moved it about (#4377). body.stale makes room for it above the bar and a view's head (app.css).
const update = document.createElement("button");
update.className = "update";
update.innerHTML = '<span>New version<span class="long"> available</span></span><b>Reload</b>';
update.hidden = true;
update.addEventListener("click", async () => { await beforeReload(); reloadPage(computerWeb); });
document.body.append(update);
const ROLES = ["primary", "accent", "sel", "hover", "card", "border", "text", "muted", "dim", "soft"];

function theme(t) {
  for (const r of ROLES) if (t?.[r]) document.documentElement.style.setProperty(`--${r}`, t[r]);
  if (t?.primary) document.querySelector('meta[name="theme-color"]').content = "#0b0b0d";
}


// Tiles from before the connection went are dimmed, so they don't pass for the present: after OFFLINE_MS, as a short
// break (the stream reconnecting, the iPad waking) mends itself before anyone could act on it
const OFFLINE_MS = 3000;
let offTimer = null;
function offline(on) {
  if (!on) {
    clearTimeout(offTimer);
    offTimer = null;
    document.body.classList.remove("offline");
  } else if (!offTimer) {
    offTimer = setTimeout(() => document.body.classList.add("offline"), OFFLINE_MS);
  }
}

function render(state) {
  const need = needCount(state?.sessions || []);
  if (state?.web && !state.cached) loadedWeb ??= state.web;
  const stale = state?.web && state.web !== loadedWeb;
  if (state?.web && !state.cached) computerWeb = state.web;
  // Three parts, the middle one centred on the bar: ← (hidden on the home, app.css) and the demo's chip; the computer;
  // the rest, Away's moon first (#4220). On a phone the bar shows on the home only (viewhead.css): a view has its own ←
  top.innerHTML = `
    <div class="top-l"><button class="home-btn" aria-label="Home">${icon("chevron-left", 24)}</button>
      ${state?.demo ? '<span class="demo">Demo</span>' : ""}</div>
    <div class="top-c"><div class="brand${window.nightdrive?.settings ? " tappable" : ""}"><img src="/logo.svg" height="18" alt="Nightdrive"><span>${esc(state?.host || "Nightdrive")}</span><i class="link ${store.online ? "" : "off"}"
      title="${store.online ? "Connected" : "No connection"}"></i></div></div>
    <div class="top-r">${editing() ? '<button class="pill arrange-done">Done</button>' : `${presenceButton(state)}
      <button class="usage-btn" aria-label="Usage">${icon("gauge", 22)}</button>
      <button class="side-btn${sideShown() ? " on" : ""}" aria-label="Dictate and Actions" aria-pressed="${sideShown()}">${icon("panel-right", 22)}</button>`}</div>`;
  update.hidden = !stale;
  document.body.classList.toggle("stale", !!stale);
  theme(state?.theme);
  offline(!store.online);
  document.title = need ? `(${need}) Nightdrive` : "Nightdrive";
}

subscribe(render);
onSide(() => render(store.state));
onEditing(() => render(store.state));       // Done in place of the bar's buttons while the tiles are put in order
setInterval(() => render(store.state), 20000);
// Before the stream's first state, the last one's theme and slots (off.js): the app opens with the computer off too
store.state = keptState();
setRegion(store.state?.region);
for (const fn of store.listeners) fn(store.state);
connect();
