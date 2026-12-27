// Studio's control surface (#5292, #5727): the song open in Studio on the computer, its picked track's sound or effects,
// the mixer and the transport for fingers, on an iPad beside the MIDI keyboard. A page of the Studio view (studio.js) over the
// whole of it: the transport over the tracks over the page. The picked track is Studio's own, as the
// keyboard plays it; the page, the synth's row and the picked effect are the iPad's. The looks and the ways were agreed on in a demo (docs/demos/studio-ipad).
import { esc, post, toast } from "./api.js";
import { backButton } from "./appframe.js";
import { glyph } from "./glyph.js";
import { awake, rest } from "./studioawake.js";
import { libs } from "./studiolibs.js";
import { act, button, live, showMeters, start, stop } from "./studiolive.js";
import { releaseAll, tap } from "./studioknob.js";
import * as Fx from "./studiofx.js";
import * as Mixer from "./studiomixer.js";
import * as Sound from "./studiosound.js";

export const available = libs !== null;
const OPENING_MS = 20000;       // how long Open Studio says it opens before it can be pressed again
const LOOK_MS = 1500;           // what went wrong shows at least this long, however soon the page is touched
const FLASH_MS = 120;           // the metronome's light on a beat
const PAGES = { sound: Sound, effects: Fx, mixer: Mixer };
let tab = "sound";              // the page shown, kept while the app is open
let view = null;                // { el, page, shown, tracks, note, asked, opening, sizes, beat, saidAt }

const PRESS = {
  restart: () => button("restart"),
  // Counting in is already on its way: Stop, though the song may not have said it plays yet
  play: t => button(t.playing || t.counting ? "stop" : "play"),
  // A keyboard's Rec (KeyboardRec.qml punch): from a stop after the count-in, which a second press ends; while the song
  // plays in and out at once, the song going on
  punch(t) {
    if (records(t) || t.recording || t.counting) button("punch");
    else toast(t.noTake || "Nothing to record from", true);
  },
  click: () => button("click"),
};
const records = t => t.canRecord !== false;

// The page shown, or to show from now on (studio.js, over the page's own Reload)
export function pageShown(name) {
  if (PAGES[name]) tab = name;
  return tab;
}

// Into el (the Studio view's); back(): to the songs. Returns what closes it
export function open(el, back) {
  const root = document.createElement("div");
  root.className = "sc";
  root.innerHTML = `<div class="sc-head">${backButton()}
      <button class="sc-hb" data-b="restart" aria-label="Play from the start">${glyph("skip-back")}</button>
      <button class="sc-hb sc-play" data-b="play" aria-label="Play">${glyph("play")}</button>
      <button class="sc-hb sc-rec" data-b="punch" aria-label="Record" aria-pressed="false"><i></i></button>
      <button class="sc-hb sc-click" data-b="click" aria-label="Metronome" aria-pressed="false">${glyph("metronome")}</button>
      <div class="sc-where" aria-label="Position"></div><div class="sc-name"></div>
      <div class="sc-pages" role="group" aria-label="Page">${Object.keys(PAGES).map(p =>
        `<button data-page="${p}">${p[0].toUpperCase() + p.slice(1)}</button>`).join("")}</div>
      <button class="sc-hb" data-b="undo" aria-label="Undo">${glyph("undo-2")}</button></div>
    <div class="sc-tracks"></div><div class="sc-page"></div><div class="sc-note"></div><div class="sc-bad" role="alert"></div>`;
  el.append(root);
  view = { el: root, page: null, shown: "", tracks: "", note: "", asked: false, opening: 0, beat: null, saidAt: 0 };
  tap(root.querySelector("[data-back]"), back);
  // On the finger down, not up: they are timed by hand
  for (const b of root.querySelectorAll('[data-b]:not([data-b="undo"])')) {
    const press = () => PRESS[b.dataset.b](live.parts.transport || {});
    b.addEventListener("pointerdown", e => { if (!e.button) press(); });
    b.addEventListener("click", e => { if (e.detail === 0) press(); });
  }
  tap(root.querySelector('[data-b="undo"]'), () => button("undo"));
  for (const b of root.querySelectorAll("[data-page]")) tap(b, () => { tab = b.dataset.page; dirty(); });
  // Two fingers are what this page is for: Safari would zoom with them, and offer its menu for one held still
  for (const n of ["gesturestart", "gesturechange", "contextmenu"]) root.addEventListener(n, e => e.preventDefault(), { passive: false });
  view.sizes = new ResizeObserver(() => { view?.page?.lay(); dirty(); });
  view.sizes.observe(root);
  // Another track picked under the mixer's fingers changes nothing there: each slider is its own track's
  start(dirty, why => { if (why !== "chain" || tab !== "mixer") releaseAll(); }, say);
  root.addEventListener("pointerdown", () => { if (performance.now() - view.saidAt > LOOK_MS) say(""); }, true);
  dirty();
  return () => {
    releaseAll();
    stop();
    rest();
    view.sizes.disconnect();
    view = null;
    root.remove();
  };
}

// What went wrong in Studio (a take the disk refused, nothing recorded): it stays until the page is touched next, as the
// hands and the eyes may be on an instrument when it comes
function say(words) {
  if (!view) return;
  if (words) view.saidAt = performance.now();
  text(".sc-bad", words);
}

// A change asks for one drawing, however many come before the screen's next
function dirty() {
  if (!view || view.asked) return;
  view.asked = true;
  requestAnimationFrame(at => { if (view) { view.asked = false; draw(at); } });
}
// The large words over the curve fall back to the row's by themselves, and Open Studio gives up waiting
setInterval(() => { if (view?.page || view?.opening) dirty(); }, 500);

// What stands in the way of the song: { text, open: offers Open Studio, over: over the song as last told }
function trouble() {
  if (live.status === "off") return { text: "No connection to the computer. Trying again…", over: !!live.parts.song };
  if (live.status === "wait") return { text: "Connecting…", over: !!live.parts.song };
  if (live.status === "closed") return { text: view.opening ? "Opening Studio…" : "Studio isn't open on the computer", open: true };
  return live.parts.song ? null : { text: "No song is open in Studio" };
}

function draw(at) {
  const { el } = view, p = live.parts, t = p.transport || {}, bad = trouble();
  if (view.opening && live.status === "open") view.opening = 0;
  if (view.opening && Date.now() - view.opening > OPENING_MS) { view.opening = 0; toast("Studio didn't open", true); }
  el.classList.toggle("bare", !!bad && !bad.over);
  el.classList.toggle("lost", !!bad?.over);
  note(bad);
  awake(!bad);
  if (bad && !bad.over) { view.shown = view.tracks = ""; view.page = null; return; }

  const play = el.querySelector(".sc-play"), going = !!(t.playing || t.counting);
  if (play.classList.contains("on") !== going || !play.dataset.set) {
    play.dataset.set = "1";
    play.classList.toggle("on", going);
    play.innerHTML = glyph(going ? "square" : "play");
    play.setAttribute("aria-label", going ? "Stop" : "Play");
  }
  record(t);
  metronome(t);
  const bpb = p.song.beatsPerBar || 4, beat = Math.max(0, t.beat || 0);
  text(".sc-where", t.counting ? String(t.countLeft) : `${Math.floor(beat / bpb) + 1}.${beat % bpb + 1}`);
  el.querySelector(".sc-where").classList.toggle("count", !!t.counting);
  text(".sc-name", p.song.name);
  el.classList.toggle("mixing", tab === "mixer");
  showMeters(tab === "mixer" || tab === "sound" && p.sound?.kind === "audio" && t.armed === p.picked);
  el.querySelector('[data-b="undo"]').disabled = !p.song.undo;

  tracks(p);
  for (const b of el.querySelectorAll("[data-page]")) {
    b.classList.toggle("on", b.dataset.page === tab);
    b.setAttribute("aria-pressed", String(b.dataset.page === tab));
  }
  const now = tab + PAGES[tab].signature();
  if (now !== view.shown) page(now);
  view.page.draw(at);
}
function record(t) {
  const b = view.el.querySelector(".sc-rec");
  b.classList.toggle("on", !!t.recording);
  b.classList.toggle("wait", !!t.counting);
  b.classList.toggle("off", !records(t) && !t.recording && !t.counting);
  b.setAttribute("aria-pressed", String(!!(t.recording || t.counting)));
  b.setAttribute("aria-label", t.counting ? "Stop the count-in" : t.recording ? "Stop recording" : "Record");
}
// Lit while on, and on each beat it clicks: the count-in's too, which are heard with it off. By the beat alone: the
// count's number comes in a message of its own, a moment after its beat
function metronome(t) {
  const b = view.el.querySelector(".sc-click"), beat = t.playing ? t.beat : null;
  b.classList.toggle("on", !!t.metronome);
  b.setAttribute("aria-pressed", String(!!t.metronome));
  if (beat === view.beat) return;
  view.beat = beat;
  if (beat === null || !t.metronome && !t.counting) return;
  b.classList.add("beat");
  setTimeout(() => b.classList.remove("beat"), FLASH_MS);
}
function text(sel, words) {
  const e = view.el.querySelector(sel);
  if (e.textContent !== words) e.textContent = words;
}

function note(bad) {
  const html = bad ? `<div>${esc(bad.text)}</div>${bad.open ? `<button class="pill main"${view.opening ? " disabled" : ""}>Open Studio</button>` : ""}` : "";
  if (html === view.note) return;
  view.note = html;
  const box = view.el.querySelector(".sc-note"), was = view;
  box.innerHTML = html;
  const b = box.querySelector("button");
  if (b) b.onclick = async () => {
    view.opening = Date.now();
    dirty();
    if (!await post("/api/studio/open") && view === was) { view.opening = 0; dirty(); }
  };
}

function tracks(p) {
  const solo = p.tracks.some(t => t.solo);
  const armed = p.transport?.armed;
  const now = JSON.stringify([p.picked, armed, getComputedStyle(view.el).getPropertyValue("--primary"),
                              p.tracks.map(t => [t.id, t.name, t.mute || solo && !t.solo])]);
  if (now === view.tracks) return;
  view.tracks = now;
  const box = view.el.querySelector(".sc-tracks"), x = box.scrollLeft;
  box.innerHTML = "";
  for (const t of p.tracks) {
    const b = document.createElement("button");
    b.className = `sc-track${t.id === p.picked ? " on" : ""}${t.mute || solo && !t.solo ? " quiet" : ""}`;
    b.setAttribute("aria-pressed", String(t.id === p.picked));
    b.innerHTML = `<i${t.id === armed ? ' class="armed"' : ""} style="background:${colour(t.id)}"></i>${esc(t.name)}`;
    tap(b, () => act({ op: "pick", track: t.id }));
    box.append(b);
  }
  box.scrollLeft = x;
  box.querySelector(".on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function page(now) {
  releaseAll();
  const box = view.el.querySelector(".sc-page");
  box.innerHTML = "";
  box.scrollTop = 0;
  view.shown = now;
  view.page = PAGES[tab].open(box, colour(live.parts.picked), dirty, colour);
  view.page.lay();
}

// Each track's own colour, as TrackColors.js has it: the theme's primary turned round the wheel by the track's id
const ORDER = [0, 3, 1, 4, 2, 5];
function colour(id) {
  const n = parseInt(getComputedStyle(view.el).getPropertyValue("--primary").trim().slice(1), 16);
  const [r, g, b] = [n >> 16 & 255, n >> 8 & 255, n & 255].map(v => v / 255);
  const top = Math.max(r, g, b), d = top - Math.min(r, g, b), l = top - d / 2;
  const hue = !d ? 0 : (top === r ? (g - b) / d + 6 : top === g ? (b - r) / d + 2 : (r - g) / d + 4) / 6;
  const k = Math.max(1, id) - 1, turn = ORDER[k % 6] / 6 + (Math.floor(k / 6) % 2) / 12 + Math.floor(k / 12) / 24;
  const sat = !d ? 0 : d / (1 - Math.abs(2 * l - 1));
  return `hsl(${((hue + turn) % 1 * 360).toFixed(1)} ${Math.max(55, sat * 100).toFixed(1)}% ${Math.min(68, Math.max(60, l * 100)).toFixed(1)}%)`;
}
