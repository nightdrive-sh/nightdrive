// The Deck view's player (deck.js, #3186), as the desktop window's player bar and more: Now playing's page (the cover,
// the track, artist and album, the playhead to drag, previous, play/pause, next, ♡, the volume and the speaker) and the
// bar under the other pages (the cover, the track, play/pause, next, the speaker; a tap on it opens Now playing).
// What plays comes from the state's `deck` (its position at `at`, moved on here while playing, as the home's tile) and
// the view's look at /api/deck/playing (its album's URI, the radio). The speaker is the computer's sound output
// (`nightdrive sound`): Deck plays through it, so picking one here moves the music, as the desktop's speaker button.
import { post, store } from "./api.js";
import { art, clock, data, esc, loadSpeakers, send } from "./deckdata.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";

const HOLD_MS = 4000;       // a pressed ⏯ shows its new state this long, or until the computer says so
const VOLUME_MS = 250;      // the volume goes this long after the slider last moved
let held = null;            // { playing, until }
let dragging = false;       // the playhead or the volume under a finger: the ticks leave it alone
let volumeTimer = 0;

// What plays now: the state's deck with the look's URIs; null with nothing loaded
export function now() {
  const d = store.state?.deck;
  if (!d?.running || !d.title) return null;
  const p = data.playing?.title === d.title ? data.playing : null;
  let n = { ...d, album_uri: p?.album_uri || "", radio: p?.radio || null };
  if (held && (Date.now() > held.until || held.playing === d.playing)) held = null;
  if (held) n = { ...n, playing: held.playing, position_ms: position(n), at: Date.now() };
  return n;
}

export function position(d) {
  if (d?.position_ms == null) return 0;
  const ms = d.position_ms + (d.playing && d.at ? Math.max(0, Date.now() - d.at) : 0);
  return d.duration_ms ? Math.min(ms, d.duration_ms) : ms;
}

function cover(d, cls) {
  if (d.album_uri) return art(d.album_uri, cls);
  return d.cover ? `<span class="${cls}"><img alt="" src="/api/deck/cover?v=${encodeURIComponent(d.cover)}"></span>`
    : `<span class="${cls} none"></span>`;
}

const btn = (act, ic, label, cls = "") =>
  `<button class="dk-btn ${cls}" data-ctl="${act}" aria-label="${label}">${icon(ic, cls.includes("dk-main") ? 26 : 22, 2)}</button>`;

function speakerName() {
  const o = data.speakers?.output;
  return o?.description || "Speaker";
}

// Now playing's page
export function nowPage() {
  const d = now();
  if (!d) {
    return `<div class="dv-np empty-now"><span class="dk-big none"></span><b>Nothing plays</b>
      <span>Pick for me plays an album from your shelf or Curated, one not played in a while</span>
      <div class="dk-abtn"><button class="pill main" data-pick="any">${glyph("dices")}<span>Pick for me</span></button>
        <button class="pill" data-pick="curated">${glyph("sparkles")}<span>From Curated</span></button></div>
      ${speakerRow()}</div>`;
  }
  const at = position(d);
  const sub = d.radio ? `${d.radio.name} radio` : d.album;
  return `<div class="dv-np">${cover(d, "dk-big")}
    <div class="dk-ninfo"><b>${esc(d.title)}</b>
      <span>${esc(d.artist)}${sub ? ` · ${d.album_uri ? `<button class="dk-link" data-album="${esc(d.album_uri)}">${esc(sub)}</button>` : esc(sub)}` : ""}</span></div>
    <div class="dk-seek"><input type="range" class="dk-pos" min="0" max="${d.duration_ms || 1}" value="${at}" aria-label="Position">
      <div class="dk-times"><span class="dk-at">${clock(at)}</span><span>${clock(d.duration_ms || 0)}</span></div></div>
    <div class="dk-ctl">${btn("like", "heart", d.liked ? "Unlike" : "Like", `dk-like${d.liked ? " liked" : ""}`)}
      ${btn("previous", "skip-back", "Previous", "filled")}
      ${btn("toggle", d.playing ? "pause" : "play", d.playing ? "Pause" : "Play", "dk-main filled")}
      ${btn("next", "skip-forward", "Next", "filled")}
      <span class="dk-btn-gap"></span></div>
    ${speakerRow()}</div>`;
}

function speakerRow() {
  const s = data.speakers;
  const vol = s?.volume ?? 0;
  return `<div class="dk-vol">${glyph(vol ? "volume-1" : "volume-x")}
      <input type="range" class="dk-volume" min="0" max="100" value="${vol}" aria-label="Volume"${s?.outputs ? "" : " disabled"}>${glyph("volume-2")}</div>
    <button class="dk-spk" data-speakers>${glyph("speaker")}<span>${esc(speakerName())}</span>${glyph("chevron-down")}</button>`;
}

// The bar under the other pages
export function barHtml() {
  const d = now();
  if (!d) return `<button class="dk-bar-t" data-page="now"><span class="dk-art none"></span><span class="dk-t"><b>Nothing plays</b><span>Now playing</span></span></button>
    <button class="dk-icon" data-speakers aria-label="Speaker">${glyph("speaker")}</button>`;
  return `<button class="dk-bar-t" data-page="now">${cover(d, "dk-art")}<span class="dk-t"><b>${esc(d.title)}</b><span>${esc(d.artist)}</span></span></button>
    ${btn("toggle", d.playing ? "pause" : "play", d.playing ? "Pause" : "Play", "dk-main filled")}${btn("next", "skip-forward", "Next", "filled")}
    <button class="dk-icon" data-speakers aria-label="Speaker: ${esc(speakerName())}">${glyph("speaker")}</button>
    <i class="dk-line" style="width:${d.duration_ms ? (100 * position(d) / d.duration_ms).toFixed(2) : 0}%"></i>`;
}

// The speakers, over the view: the outputs as the Sound menu lists them, the one playing checked
export function speakersSheet() {
  const s = data.speakers;
  const rows = s?.error ? `<div class="empty">${esc(s.error)}</div>` : !s?.outputs ? `<div class="empty">Loading…</div>`
    : s.outputs.map(o => `<button class="dk-row${o.current ? " on" : ""}" data-output="${esc(o.name)}">
        <span class="dk-art none">${glyph(/raop|airplay|roc|tunnel/i.test(o.name) ? "cast" : /bluez/i.test(o.name) ? "headphones" : "speaker")}</span>
        <span class="dk-t"><b>${esc(o.description)}</b></span>${o.current ? glyph("check", "dk-go") : ""}</button>`).join("");
  return `<div class="dk-sheet" role="dialog" aria-label="Sound output"><div class="dk-shead"><b>Sound output</b>
    <button class="close" data-sheet-close aria-label="Close">${icon("x", 18)}</button></div><div class="dk-srows">${rows}</div></div>`;
}

// A press on the player's parts; true when it was one
export function playerClick(e, redraw) {
  const c = e.target.closest("[data-ctl]");
  if (c) {
    const d = now();
    if (c.dataset.ctl === "toggle" && d) {
      held = { playing: !d.playing, until: Date.now() + HOLD_MS };
      setTimeout(redraw, HOLD_MS + 100);
    }
    redraw();
    post("/api/deck/control", { action: c.dataset.ctl }).then(ok => { if (!ok) { held = null; redraw(); } });
    return true;
  }
  const o = e.target.closest("[data-output]");
  if (o && !o.classList.contains("on")) { send("speaker", { name: o.dataset.output }); return true; }
  const p = e.target.closest("[data-pick]");
  if (p) { send("play", { pick: p.dataset.pick }); return true; }
  return false;
}

// The playhead and the volume: drag, let go to send
export function bindInputs(el) {
  el.addEventListener("input", e => {
    if (e.target.matches(".dk-pos")) {
      dragging = true;
      el.querySelector(".dk-at").textContent = clock(+e.target.value);
    } else if (e.target.matches(".dk-volume")) {
      dragging = true;
      clearTimeout(volumeTimer);
      const v = +e.target.value;
      volumeTimer = setTimeout(() => send("volume", { volume: v }).finally(() => { dragging = false; }), VOLUME_MS);
    }
  });
  el.addEventListener("change", e => {
    if (e.target.matches(".dk-pos")) {
      const ms = +e.target.value;
      send("seek", { ms }).finally(() => { dragging = false; });
    }
  });
}

// Each second while playing: the playhead moves on, as the computer's does
export function tick(el) {
  const d = now();
  if (!d || dragging) return;
  const at = position(d);
  const pos = el.querySelector(".dk-pos");
  if (pos) { pos.value = at; el.querySelector(".dk-at").textContent = clock(at); }
  const line = el.querySelector(".dk-line");
  if (line && d.duration_ms) line.style.width = `${(100 * at / d.duration_ms).toFixed(2)}%`;
}

export const busy = () => dragging;
export { loadSpeakers };
