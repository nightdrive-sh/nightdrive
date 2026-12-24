// Podcasts' player on the page (#5741): the bar at the view's foot with what plays, and Now playing over the view, which
// a tap on the bar opens. The sound is the iOS app's own (podcastsdata.js); these are its buttons. Played on another
// device a moment ago they say which, and Play goes on here from the same place.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { coverHtml } from "./podcastrows.js";
import { bridge, clock, data, day, elsewhere, live, place, plays, secs, toggle } from "./podcastsdata.js";

let dragging = false;
export const letGo = () => { dragging = false; };

const skips = () => ({ back: data.settings?.back || 15, on: data.settings?.on || 30 });
const skip = (way, n) => `<button class="pd-skip" data-act="${way}" aria-label="${way === "back" ? "Back" : "On"} ${n} seconds">${
  glyph(way === "back" ? "rotate-ccw" : "rotate-cw")}<b>${n}</b></button>`;
const play = (e, cls) => { const on = plays(e), wait = on && live.loading;
  return `<button class="${cls}${wait ? " wait" : ""}" data-act="now" aria-label="${on ? "Pause" : "Play"} ${esc(e.title)}">${glyph(wait ? "loader" : on ? "pause" : "play")}</button>`; };
const where = e => { const d = elsewhere();
  return d ? `<span class="pd-else">${glyph("headphones")}On ${esc(d)}</span>` : `<span>${esc(e.podcast)}</span>`; };
const part = e => { const s = secs(e); return s ? Math.min(100, place(e) / s * 100) : 0; };

export function barHtml() {
  const e = data.now;
  if (!bridge || !e) return "";
  const s = skips();
  return `<div class="pd-mini"><button class="pd-open" data-act="open-now" aria-label="Now playing: ${esc(e.title)}">
      ${coverHtml(e.image)}<span class="af-t"><b>${esc(e.title)}</b>${where(e)}</span></button>
    <span class="pd-wide">${skip("back", s.back)}</span>${play(e, "pd-big")}${skip("on", s.on)}
    <i class="pd-line"><i></i></i></div>`;
}

export function nowHtml() {
  const e = data.now;
  if (!e) return "";
  const s = skips();
  return `<div class="pd-now-head"><button class="af-back" data-act="close-now" aria-label="Close">${glyph("chevron-down")}</button>
      <span class="sec">Now playing</span><button class="af-tool" data-act="now-queue" aria-label="Up Next">${glyph("list-music")}</button></div>
    <div class="pd-now-in">${coverHtml(e.image, "big")}
      <button class="pd-now-title" data-act="now-episode"><b>${esc(e.title)}</b></button>
      <div class="pd-now-sub">${elsewhere() ? where(e) : `<button data-act="now-podcast">${esc(e.podcast)}</button>`}<span>${esc(day(e.published))}</span></div>
      <input type="range" class="pd-seek" min="0" max="${Math.max(1, Math.round(secs(e)))}" step="1" aria-label="Position">
      <div class="pd-times"><span class="pd-at"></span><span class="pd-rest"></span></div>
      <div class="pd-buttons">${skip("back", s.back)}${play(e, "pd-huge")}${skip("on", s.on)}</div></div>`;
}

// Where it is, in the bar and in Now playing, without drawing them again
export function tickPlayer(el) {
  const e = data.now;
  if (!e || !el) return;
  const line = el.querySelector(".pd-line i"), seek = el.querySelector(".pd-seek");
  if (line) line.style.width = `${part(e).toFixed(2)}%`;
  if (!seek) return;
  const s = Math.round(secs(e)), at = dragging ? +seek.value : Math.round(place(e));
  if (s && +seek.max !== s) seek.max = s;
  if (!dragging) seek.value = at;
  seek.style.setProperty("--at", `${s ? at / s * 100 : 0}%`);
  el.querySelector(".pd-at").textContent = clock(at);
  el.querySelector(".pd-rest").textContent = s ? `−${clock(s - at)}` : "";
}

// A press on one of its buttons; false when it was none of them
export function playerAct(what) {
  const s = skips();
  if (what === "now") toggle(data.now);
  else if (what === "back") bridge?.skip(-s.back);
  else if (what === "on") bridge?.skip(s.on);
  else return false;
  return true;
}
export function seeking(el) { dragging = true; tickPlayer(el); }
export function seekTo(input) { dragging = false; bridge?.seek(+input.value); }
