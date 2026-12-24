// Podcasts' pages (podcasts.js, #5741): a podcast's (its cover, what it is about, Subscribe, its episodes), an
// episode's (Play, Up Next, Download, what it is about), Search and the phone's settings. Each gives [key, html] rows
// for patch() (podcastrows.js).
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { coverHtml, episodeRow, foundRow } from "./podcastrows.js";
import { bridge, clock, data, day, here, left, live, pages, place, plays, podcastOf } from "./podcastsdata.js";

const empty = text => [["empty", `<div class="af-empty">${esc(text)}</div>`]];

// A feed's plain text: its web addresses are links, each paragraph its own
export function aboutHtml(text) {
  return String(text || "").split(/\n\s*\n/).map(p => p.trim()).filter(Boolean).map(p => "<p>" +
    p.split(/(https?:\/\/[^\s<>"']+[^\s<>"'.,;:!?)\]])/).map((s, i) => i % 2 ? `<a href="${esc(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : esc(s))
      .join("").replace(/\n/g, "<br>") + "</p>").join("");
}

const SHOWN = 100;      // a podcast's episodes drawn at first: it may have thousands
export function podcastPage(pid, { all = false, error = "" } = {}) {
  const p = pages.get(pid);
  if (!p) return empty(error || "Loading…");
  const rows = p.items || [];
  const head = `<div class="pd-head">${coverHtml(p.image, "big")}<div class="pd-who"><h3>${esc(p.title)}</h3>
      <span class="pd-by">${esc(p.author)}</span>${p.error ? `<span class="bad">${esc(p.error)}</span>` : ""}
      <div class="pd-btns">${p.subscribed ? `<button class="pill" data-act="unsubscribe">${glyph("check")}<span>Subscribed</span></button>`
        : `<button class="pill main" data-act="subscribe">${glyph("plus")}<span>Subscribe</span></button>`}</div></div>
    <div class="pd-about">${aboutHtml(p.about)}</div></div>`;
  return [["head", head], ["title", `<div class="af-day">Episodes</div>`],
    ...(rows.length ? rows.slice(0, all ? rows.length : SHOWN).map(e => [e.id, episodeRow(e, { cover: false, dated: true })]) : empty("No episodes yet.")),
    ...(!all && rows.length > SHOWN ? [["all", `<button class="pill pd-all" data-act="all">All ${rows.length} episodes</button>`]] : [])];
}

function fileButton(e) {
  if (!bridge) return "";
  const coming = data.coming[e.id];
  const [g, words] = here(e) ? ["check", "Downloaded"] : coming != null ? ["x", "Downloading"] : ["arrow-down-to-line", "Download"];
  return `<button class="pill" data-act="file">${coming != null && !here(e) ? `<i class="pd-file ring" data-coming="${esc(e.id)}"></i>` : glyph(g)}<span>${words}</span></button>`;
}

export function episodePage(e) {
  const on = plays(e), at = place(e);
  const sub = [day(e.published), left(e)].filter(Boolean).join(" · ");
  return [["episode", `<div class="pd-ep" data-ep="${esc(e.id)}"><div class="pd-head ep">${coverHtml(e.image, "big")}<div class="pd-who">
      <button class="pd-from" data-pod="${esc(podcastOf(e.id))}">${esc(e.podcast)}</button><h3>${esc(e.title)}</h3><span class="pd-by">${esc(sub)}</span></div></div>
    <div class="pd-btns">${bridge ? `<button class="pill main" data-act="play">${glyph(on && live.loading ? "loader" : on ? "pause" : "play")}<span>${
        on ? "Pause" : at > 0 ? `Continue at ${clock(at)}` : "Play"}</span></button>` : ""}
      <button class="pill" data-act="queued">${glyph(e.queued ? "check" : "list-plus")}<span>${e.queued ? "In Up Next" : "Up Next"}</span></button>
      ${fileButton(e)}<button class="pill" data-act="more" aria-label="More">${glyph("ellipsis")}</button></div>
    <div class="pd-about">${aboutHtml(e.about)}</div></div>`]];
}

// find: { words, found (null before the first search), busy, error }
export function searchPage(find) {
  const field = `<form class="pd-find"><span class="pd-field">${glyph("search")}<input type="search" name="q" placeholder="Podcasts, or a feed's address"
      autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" maxlength="300" value="${esc(find.words)}"></span></form>`;
  const rest = find.busy ? empty("Searching…") : find.error ? empty(find.error)
    : !find.found ? empty("Search Apple's podcast directory. Only the words go there.")
    : find.found.length ? find.found.map(r => [r.id, foundRow(r)]) : empty("Nothing found.");
  return [["field", field], ...rest];
}

export function settingsPage() {
  const s = data.settings;
  if (!s) return empty("Loading…");
  const pick = (key, label, all) => [key, `<div class="pd-set"><span>${label}</span><div class="pd-picks">${
    all.map(n => `<button class="pd-pick${s[key] === n ? " on" : ""}" data-set="${key}" data-n="${n}" aria-pressed="${s[key] === n}">${n} s</button>`).join("")}</div></div>`];
  return [pick("back", "Skip back", s.backs), pick("on", "Skip on", s.ons),
    ["downloads", `<div class="pd-set"><span>Download Up Next<small>Its first episodes come by themselves on Wi-Fi, and go once heard.</small></span>
      <button class="pd-switch${s.downloads ? " on" : ""}" role="switch" aria-checked="${!!s.downloads}" data-set="downloads" aria-label="Download Up Next"><i></i></button></div>`]];
}
