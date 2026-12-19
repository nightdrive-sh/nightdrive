// A Reader story open on the page (#5420): the article pane of the Reader view (reader.js), as the window's ArticleView.
// Its bar: ← where it is open over the list, the feed and how long ago, then Read later, Save and the story on its own
// site; under it the picture, the headline in Newsreader's display type, the author, and the text as Reader's blocks
// (readerview.py made them HTML again with only <b> <i> <br> and http(s) links), in Newsreader at a reading width,
// scrolled. The text comes from the computer (`reader article ID`): one not kept is read from its page there, which
// takes a moment; a page that won't open shows the feed's summary with the reason, as the window does.
// A text that had to be waited for comes in a block at a time (#5481), so it reads as arriving rather than popping in;
// one already here (kept, or opened again) shows at once.
// Read later is a queue: a story there leaves it once read to its end (its last lines in sight a moment, ArticleView's
// endTimer), and stays in the list until another is opened.
import { esc, get, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { openPictures } from "./lightbox.js";
import { data, feedName, keepInLater, setMark } from "./readerdata.js";

const END_MS = 1500;      // the end in sight this long: read to it (ArticleView.qml's endTimer)
const cache = new Map();  // id → the article's answer: a story opened again shows at once
let shown = null;         // { pane, id, observer, timer }

// "40 min", "3 h", "Yesterday", "Thu", "19 Nov": a story's age, as the window's cards (Regional.age)
export function ago(epoch, now = Date.now() / 1000) {
  const s = now - epoch, t = new Date(epoch * 1000);
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min`;
  if (s < 86400) return `${Math.round(s / 3600)} h`;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (t >= today - 864e5) return "Yesterday";
  if (t >= today - 6 * 864e5) return t.toLocaleDateString("en-GB", { weekday: "short" });
  return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

function barHtml(st, full) {
  const later = st.later ? "clock-check" : "clock-plus", saved = st.saved ? "bookmark-check" : "bookmark";
  return `<div class="ra-bar">
    ${full ? `<button class="af-back ra-back" data-back aria-label="Back">${glyph("chevron-left")}</button>` : ""}
    <span class="ra-from"><b>${esc(feedName(st.feed))}</b><span>${esc(ago(st.published))}</span></span>
    <button class="ra-act${st.later ? " on" : ""}" data-mark="later" aria-label="${st.later ? "In Read later" : "Read later"}">${glyph(later)}</button>
    <button class="ra-act${st.saved ? " on" : ""}" data-mark="saved" aria-label="${st.saved ? "Saved" : "Save"}">${glyph(saved)}</button>
    ${st.link ? `<a class="ra-act" href="${esc(st.link)}" target="_blank" rel="noopener noreferrer" aria-label="Open in the browser">${glyph("external-link")}</a>` : ""}
  </div>`;
}

const ratio = (w, h) => w && h ? ` style="aspect-ratio:${w}/${h}"` : "";

// in: the text came after a wait, so each block fades up after the one before it (reader.css .ra-in, its --i)
function blockHtml(b, i, in_) {
  const a = in_ ? ` class="ra-in" style="--i:${i}"` : "";
  if (b.t === "img") {
    return `<figure${a}><button class="ra-pic" data-src="${esc(b.src)}"><img src="${esc(b.src)}" alt="${esc(b.cap)}" loading="lazy"${ratio(b.w, b.h)}></button>
      ${b.cap ? `<figcaption>${esc(b.cap)}</figcaption>` : ""}</figure>`;
  }
  // b.h is readerview.py's HTML: only <b> <i> <br> and links, everything else escaped there
  if (b.t === "h") return `<h3${a}>${b.h}</h3>`;
  if (b.t === "q") return `<blockquote${a}>${b.h}</blockquote>`;
  if (b.t === "li") return `<p class="ra-li${in_ ? " ra-in" : ""}"${in_ ? ` style="--i:${i}"` : ""}><span>${esc(b.n)}</span><span>${b.h}</span></p>`;
  if (b.t === "pre") return `<pre${a}>${b.h}</pre>`;
  return `<p${a}>${b.h}</p>`;
}

function bodyHtml(st, art, in_) {
  const pic = art?.image || st.image;
  const head = `${pic ? `<button class="ra-pic ra-hero" data-src="${esc(pic.url)}"><img src="${esc(pic.url)}" alt=""${ratio(pic.w, pic.h)}></button>` : ""}
    <h1>${esc(st.title)}</h1>${st.author ? `<div class="ra-by">${esc(st.author)}</div>` : ""}`;
  if (!art) return `${head}<div class="ra-wait">Loading…</div>`;
  const why = art.error ? `<div class="ra-note${in_ ? " ra-in" : ""}" style="--i:0">The page didn't open (${esc(art.error)}): this is the feed's summary.</div>` : "";
  return `${head}${why}<div class="ra-text">${art.blocks.map((b, i) => blockHtml(b, i + !!why, in_)).join("")}</div><div class="ra-end"></div>`;
}

// The story st in pane; full: open over the list (its own ←). Drawn again only where it changed: the bar for a mark,
// the text once it comes, so a look at the list meanwhile leaves the page, its scroll and its pictures as they are
export function showArticle(pane, st, { full = false } = {}) {
  if (shown?.id !== st.id || shown.pane !== pane) { stop(); shown = { pane, id: st.id }; }
  const art = cache.get(st.id);
  if (!art) shown.waited = true;   // kept for this story's later redraws, so their HTML stays the same and isn't redrawn
  const bar = barHtml(st, full), body = bodyHtml(st, art, !!shown.waited);
  if (shown.body !== body) {
    const top = shown.body ? pane.querySelector(".ra-scroll")?.scrollTop || 0 : 0;
    pane.innerHTML = `${bar}<div class="ra-scroll"><div class="ra-page">${body}</div></div>`;
    pane.querySelector(".ra-scroll").scrollTop = top;
    shown.body = body;
    // Only a text that came: one whose page didn't open is no read to its end (ArticleView's atEnd, !error)
    if (art && !art.error && art.blocks.length) watchEnd(pane, st);
  } else if (shown.bar !== bar) {
    pane.querySelector(".ra-bar").outerHTML = bar;
  }
  shown.bar = bar;
  if (!art && !shown.asked) { shown.asked = true; fetchArticle(pane, st.id, full); }
}

async function fetchArticle(pane, id, full) {
  try {
    const got = await get(`/api/reader/article/${encodeURIComponent(id)}`);
    if (got.error && !got.blocks) throw new Error(got.error);
    cache.set(id, got);
  } catch (e) {
    cache.set(id, { blocks: [], error: e?.message || "no answer", image: null });
    setTimeout(() => cache.delete(id), 30000);      // a moment later, opened again it is asked for again
  }
  const st = data.items.find(x => x.id === id);
  if (shown?.id === id && shown.pane === pane && st) showArticle(pane, st, { full });
}

// Read to its end: out of Read later (it stays in the list until another story opens)
function watchEnd(pane, st) {
  shown.observer?.disconnect();
  const end = pane.querySelector(".ra-end");
  if (!end) return;
  shown.observer = new IntersectionObserver(([e]) => {
    clearTimeout(shown?.timer);
    if (!e.isIntersecting || !shown) return;
    shown.timer = setTimeout(() => {
      const now = data.items.find(x => x.id === st.id);
      if (now?.later) { keepInLater(st.id); setMark(st.id, "later", false); }
    }, END_MS);
  }, { root: pane.querySelector(".ra-scroll") });
  shown.observer.observe(end);
}

export function stop() {
  if (!shown) return;
  shown.observer?.disconnect();
  clearTimeout(shown.timer);
  shown = null;
}

// The bar's buttons and a picture's tap; true when the click was the article's
export function articleClick(e, st) {
  const mark = e.target.closest(".ra-act[data-mark]");
  if (mark) {
    const key = mark.dataset.mark, on = !st[key];
    setMark(st.id, key, on).then(ok => ok && toast(key === "later" ? (on ? "In Read later" : "Out of Read later")
      : (on ? "Saved" : "No longer saved")));
    return true;
  }
  const pic = e.target.closest(".ra-pic");
  if (pic) {
    const pics = [...pic.closest(".ra-page").querySelectorAll(".ra-pic")].map(p => ({ url: p.dataset.src }));
    openPictures(pics, Math.max(0, pics.findIndex(p => p.url === pic.dataset.src)));
    return true;
  }
  return false;
}
