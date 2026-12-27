// What the home's low tiles show larger than 2×1 (#5960; tilefaces.css): at 4×1 the newest item, at 4×2 a short list or a
// player, at 4×3 a longer list with more on each row. A small provider for each app, of what its view's data has
// already; `at` is the size's place in homepack.js SIZES. "" when there is nothing to list: the tile is its name and state.
// Now playing's are its own (tiledeck.js, deck.css).
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { glyph } from "./glyph.js";
import { data as notes, when } from "./notedata.js";
import { data as reader, feedName, newCount, stories } from "./readerdata.js";
import { ago } from "./readerart.js";
import { data as maps } from "./mapsdata.js";
import { openMaps } from "./maps.js";
import { bridge, clock, cover, data as podcasts, left, live, onPlace, place, plays, secs, span, toggle } from "./podcastsdata.js";

// A picture over its app's icon, which shows until it comes and when it doesn't (home.js)
export const picture = (src, ic, cls = "") => `<span class="tf-pic ${cls}">${icon(ic, cls ? 32 : 18, 1.8)}${
  src ? `<img src="${esc(src)}" alt="" decoding="async">` : ""}</span>`;
// A second line is text, or { html } where a part of it has a colour (a task's late day, #5996)
const second = sub => sub ? `<span>${sub.html ?? esc(sub)}</span>` : "";
const words = (title, sub) => `<div class="tf-words"><b>${esc(title)}</b>${second(sub)}</div>`;
// at: what a tap on the row is told by, an attribute
export const row = (lead, title, sub, end, at = "") => `<div class="tf-row"${at}>${lead}${words(title, sub)}${end ? `<em>${esc(end)}</em>` : ""}</div>`;

export const line = (ic, name, chip, title, sub) => `<div class="tf-line"><span class="tf-ic">${icon(ic, 24, 1.8)}</span>
  <div class="tf-words"><small>${name}<em>${chip}</em></small><b>${esc(title)}</b>${second(sub)}</div></div>`;
export const list = (ic, name, chip, rows) => `<div class="tf-list"><div class="tf-cap">${icon(ic, 18, 1.8)}<b>${name}</b><em>${chip}</em></div>
  <div class="tf-rows">${rows.join("")}</div></div>`;
export const by = (...parts) => parts.filter(Boolean).join(" · ");

export function readerFace(at) {
  const n = newCount(), top = reader.error ? [] : stories("new").filter(x => !x.read).slice(0, at > 3 ? 4 : 3);
  if (!top.length) return "";
  const chip = `${n} new`, [x] = top;
  if (at === 2) return line("bookmark", "Reader", chip, x.title, by(feedName(x.feed), ago(x.published)));
  return list("bookmark", "Reader", chip, top.map(x => at > 3
    ? row(picture(x.image?.url, "bookmark"), x.title, by(feedName(x.feed), ago(x.published)))
    : row("", x.title, "", ago(x.published))));
}

// The notes last edited (Jari, 25.12.2026)
export function notesFace(at) {
  const n = notes.notes.length;
  const top = [...notes.notes].sort((a, b) => new Date(b.modified) - new Date(a.modified)).slice(0, at > 3 ? 4 : 3);
  if (!top.length) return "";
  const chip = `${n} note${n === 1 ? "" : "s"}`, [x] = top;
  if (at === 2) return line("note", "Notes", chip, x.title, by(`Edited ${when(x.modified)}`, x.folder));
  return list("note", "Notes", chip, top.map(x => row("", x.title, at > 3 ? x.excerpt : "", when(x.modified))));
}

// The user's own places, Home and Work first, as the sidebar's (#6020): a tap on one opens the map there
const mark = p => `<span class="tf-pic">${glyph(p.glyph || "star")}</span>`;
export function mapsFace(at) {
  const n = maps.places.length, at4 = at > 3, chip = `${n} place${n === 1 ? "" : "s"}`;
  if (!n) return "";
  if (at === 2) return line("map", "Maps", chip, maps.places.slice(0, 4).map(p => p.name).join(" · "), "");
  return list("map", "Maps", chip, maps.places.slice(0, at4 ? 4 : 3).map((p, i) => row(at4 ? mark(p) : "", p.name, at4 ? p.brief : "", at4 ? "" : p.brief, ` data-place="${i}"`)));
}
export function mapsTap(ev) {
  const p = maps.places[ev.target.closest("[data-place]")?.dataset.place];
  if (p) openMaps(p);
  return !!p;
}

// What plays or played last, else the next one to hear. Only the iOS app plays: a browser has no buttons, and the new
// episodes in the player's place
const episode = () => podcasts.now && !(podcasts.now.played && !place(podcasts.now)) ? podcasts.now
  : podcasts.queue[0] || podcasts.new[0] || null;
const button = (act, label, inside, cls = "") => `<button class="tf-btn ${cls}" data-tap="${act}" aria-label="${esc(label)}">${inside}</button>`;
const playButton = e => bridge ? button("toggle", `${plays(e) ? "Pause" : "Play"} ${e.title}`,
  icon(plays(e) ? "pause" : "play", 20, 2), "tf-main") : "";

export function podcastsFace(at) {
  const e = episode(), pic = (e, cls) => picture(cover(e.image), "podcast", cls);
  const rows = n => podcasts.new.filter(x => x.id !== e.id).slice(0, n).map(x => row(pic(x), x.title, x.podcast, x.secs ? span(x.secs) : ""));
  if (!e) return "";
  if (at === 2) return `<div class="tf-line">${pic(e, "tf-mid")}${words(e.title, by(e.podcast, left(e)))}${playButton(e)}</div>`;
  if (!bridge) {
    const all = [e, ...podcasts.new.filter(x => x.id !== e.id)].slice(0, at > 3 ? 4 : 3);
    return list("podcast", "Podcasts", `${podcasts.new.length} new`, all.map(x => at > 3
      ? row(pic(x), x.title, x.podcast, x.secs ? span(x.secs) : "") : row("", x.title, "", x.podcast)));
  }
  const s = podcasts.settings || {}, back = s.back || 15, on = s.on || 30, has = e.id === live.id;
  const more = at > 3 ? rows(2) : [];
  return `<div class="tf-player">${pic(e, "tf-big")}<div class="tf-side"><b>${esc(e.title)}</b><span>${esc(e.podcast)}</span>
      <div class="tf-btns">${has ? button("back", `Back ${back} seconds`, glyph("rotate-ccw")) : ""}${playButton(e)}${
        has ? button("on", `On ${on} seconds`, glyph("rotate-cw")) : ""}</div>
      <div class="tf-head"><span class="tf-at"></span><span class="tf-track"><i></i></span><span>${clock(secs(e))}</span></div></div></div>
    ${at > 3 ? `<div class="tf-more">${more.length ? `<div class="tf-sec">New episodes</div>${more.join("")}` : ""}</div>` : ""}`;
}
// Before there is one, or with none (tilewait.js): the player's cover, still its icon, and beside it the name
export function podcastsFrame(at, words, spin) {
  if (!bridge && at > 2) return list("podcast", "Podcasts", "", [`<div class="tf-wait">${spin || `<span>${esc(words)}</span>`}</div>`]);
  const side = `<b>Podcasts</b><span>${esc(words)}</span>`, wait = spin && `<div class="tf-wait">${spin}</div>`;
  if (at === 2) return `<div class="tf-line">${picture("", "podcast", "tf-mid")}<div class="tf-words">${side}</div>${wait}</div>`;
  return `<div class="tf-player">${picture("", "podcast", "tf-big")}<div class="tf-side">${side}${wait}</div></div>${at > 3 ? '<div class="tf-more"></div>' : ""}`;
}

// The playhead alone, twice a second while it plays: a button under a finger stays
export function podcastsTick(el) {
  const at = el?.querySelector(".tf-at"), e = at && episode();
  if (!e) return;
  const now = clock(place(e));
  if (at.textContent !== now) at.textContent = now;
  el.querySelector(".tf-track i").style.width = `${secs(e) ? Math.min(100, 100 * place(e) / secs(e)) : 0}%`;
}
onPlace(() => podcastsTick(document.querySelector('section.home [data-tile="podcasts"]')));

export function podcastsTap(ev) {
  const act = ev.target.closest("[data-tap]")?.dataset.tap, s = podcasts.settings || {}, e = episode();
  if (!act || !e) return false;
  if (act === "toggle") toggle(e);
  else bridge?.skip(act === "back" ? -(s.back || 15) : s.on || 30);
  return true;
}
