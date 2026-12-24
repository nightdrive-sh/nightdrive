// What Podcasts' lists are drawn of (podcasts.js, #5741): a cover, an episode's row with its place and its download, a
// podcast's card and row, and an episode's menu. Lists are patched row by row, so one that changed doesn't make the
// others' covers load again.
import { esc, sheet } from "./api.js";
import { glyph } from "./glyph.js";
import { act, bridge, cover, data, day, here, left, live, place, playable, plays, podcastOf, secs, toggle } from "./podcastsdata.js";

// The glyph under a cover shows until the picture has come, and where there is none (podcasts.js hides a broken one)
export const coverHtml = (url, cls = "") => `<span class="pd-cover${cls ? " " + cls : ""}">${glyph("podcast")}${
  url ? `<img src="${esc(cover(url))}" alt="" loading="lazy" decoding="async">` : ""}</span>`;

const drawn = new WeakMap();        // element → the HTML it was made of
// Items are [key, html], html one element each; those as they were stay the elements they were
export function patch(box, items) {
  const had = new Map([...box.children].map(el => [el.dataset.key, el]));
  let next = box.firstElementChild;
  for (const [key, html] of items) {
    let el = had.get(key);
    had.delete(key);
    if (!el || drawn.get(el) !== html) {
      const t = document.createElement("template");
      t.innerHTML = html;
      const made = t.content.firstElementChild;
      made.dataset.key = key;
      drawn.set(made, html);
      if (el) { if (el === next) next = made; el.replaceWith(made); } else box.insertBefore(made, next);
      el = made;
    }
    if (el === next) next = el.nextElementSibling; else box.insertBefore(el, next);
  }
  for (const el of had.values()) el.remove();
}

export const share = e => { const s = secs(e); return s ? Math.min(100, place(e) / s * 100) : 0; };

function fileMark(e) {
  if (here(e)) return `<i class="pd-file here" title="Downloaded">${glyph("arrow-down-to-line")}</i>`;
  return data.coming[e.id] != null ? `<i class="pd-file ring" data-coming="${esc(e.id)}"></i>` : "";
}

export function playButton(e, cls = "") {
  if (!bridge) return "";
  const on = plays(e), wait = on && live.loading;
  return `<button class="pd-play${on ? " on" : ""}${wait ? " wait" : ""}${cls ? " " + cls : ""}" data-act="play" aria-label="${on ? "Pause" : "Play"} ${esc(e.title)}">${
    glyph(wait ? "loader" : on ? "pause" : "play")}</button>`;
}

// about: what its second line says besides the time: its podcast (the lists), or its day (a podcast's page)
export function episodeRow(e, { cover: withCover = true, dated = false, grip = false } = {}) {
  const heard = e.played && !(place(e) > 0), dim = !!bridge && !playable(e);
  const words = [dated ? day(e.published) : "", `<span class="pd-left">${esc(left(e))}</span>`, dated ? "" : esc(e.podcast)];
  return `<div class="af-item pd-row${plays(e) ? " playing" : ""}${heard ? " heard" : ""}${dim ? " away" : ""}" data-ep="${esc(e.id)}">
    ${withCover ? coverHtml(e.image) : ""}
    <span class="af-t"><b>${esc(e.title)}</b><span>${fileMark(e)}${words.filter(w => w && !w.endsWith("></span>")).join(" · ")}</span>${
      place(e) > 0 ? `<span class="pd-bar"><i style="width:${share(e).toFixed(1)}%"></i></span>` : ""}</span>
    <button class="pd-more" data-act="more" aria-label="More">${glyph("ellipsis")}</button>${playButton(e)}${
      grip ? `<span class="pd-grip" aria-label="Move">${glyph("grip-vertical")}</span>` : ""}</div>`;
}

export const podcastCard = p => `<button class="pd-card" data-pod="${esc(p.id)}">${coverHtml(p.image)}<b>${esc(p.title)}</b><span>${
  p.error ? `<i class="bad">${esc(p.error)}</i>` : esc(p.author)}</span></button>`;

export const foundRow = r => `<div class="af-item pd-found" data-feed="${esc(r.feed)}">${coverHtml(r.image)}
  <span class="af-t"><b>${esc(r.title)}</b><span>${esc([r.author, r.genre].filter(Boolean).join(" · "))}</span></span>
  ${r.subscribed ? `<span class="pd-sub">${glyph("check")}</span>` : ""}</div>`;

// The place as it plays, in the rows drawn: their time left and their line
export function tickRows(root) {
  const e = data.now;
  if (!e || e.id !== live.id) return;
  for (const row of root.querySelectorAll(`.pd-row[data-ep="${CSS.escape(e.id)}"]`)) {
    const l = row.querySelector(".pd-left"), b = row.querySelector(".pd-bar i"), words = left(e);
    if (l && l.textContent !== words) l.textContent = words;
    if (b) b.style.width = `${share(e).toFixed(1)}%`;
  }
}
// The downloads on their way: how much of each has come (turning while that isn't known)
export function tickRings(root) {
  for (const r of root.querySelectorAll("[data-coming]")) {
    const part = data.coming[r.dataset.coming] ?? -1;
    r.classList.toggle("turns", part < 0);
    r.style.setProperty("--part", `${Math.round(Math.max(0, part) * 100)}%`);
  }
}

// An episode's menu. go(pid): its podcast's page; undo(text, fn): a toast with Undo
export function episodeMenu(e, { go, undo, inPodcast }) {
  const ref = { episode: e.id, ...(e.feed ? { feed: e.feed } : {}) };
  const rows = [
    bridge && [plays(e) ? "pause" : "play", plays(e) ? "Pause" : "Play", () => toggle(e)],
    ["list-start", "Play next", () => act("queue", { ...ref, at: 1 })],
    e.queued ? ["list-x", "Remove from Up Next", () => unqueue(e, undo)] : ["list-plus", "Add to Up Next", () => act("queue", ref)],
    e.played || place(e) > 0 ? ["rotate-ccw", e.played ? "Mark as not played" : "Start it over", () => act("unplayed", ref)] : null,
    e.played ? null : ["check", "Mark as played", () => markPlayed(e, undo)],
    bridge && (here(e) || data.coming[e.id] != null
      ? ["trash-2", here(e) ? "Remove the download" : "Stop the download", () => act("undownload", ref)]
      : ["arrow-down-to-line", "Download", () => act("download", ref)]),
    inPodcast ? null : ["podcast", "Go to the podcast", () => go(podcastOf(e.id), e.feed)],
  ].filter(Boolean);
  const s = sheet(`<div class="row"><span class="sec">${esc(e.title)}</span></div><div class="pd-menu">${
    rows.map(([g, label], i) => `<button class="af-row" data-i="${i}">${glyph(g)}<span>${esc(label)}</span></button>`).join("")}</div>`,
  { cls: "small" });
  s.el.addEventListener("click", ev => {
    const b = ev.target.closest("[data-i]");
    if (b) { s.close(); rows[+b.dataset.i][2](); }
  });
}

export async function unqueue(e, undo) {
  const ref = { episode: e.id, ...(e.feed ? { feed: e.feed } : {}) }, was = data.queue.findIndex(q => q.id === e.id) + 1;
  if (await act("unqueue", { episode: e.id })) undo("Removed from Up Next", () => act("queue", { ...ref, at: was || 1 }));
}

// Undone, it is where it was: how far it was heard, and its place in Up Next
export async function markPlayed(e, undo) {
  const ref = { episode: e.id, ...(e.feed ? { feed: e.feed } : {}) }, at = place(e), was = data.queue.findIndex(q => q.id === e.id) + 1;
  if (await act("played", ref)) {
    undo("Marked as played", async () => {
      await act(at > 0 ? "place" : "unplayed", { ...ref, to: at });
      if (was) await act("queue", { ...ref, at: was });
    });
  }
}
