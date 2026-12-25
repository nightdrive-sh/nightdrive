// The Reader view's stories (#5420, protocol.md › Reader): the computer's Reader feeds and articles (readerview.py),
// listed as the window lists them. The lists are shell.qml's filter(): New the stories lib/rank.py scores (the unread of
// the last three days, the most important first), Read later the newest put there first, Saved, and a feed's own; the
// feeds in the window's order (FeedOrder.js) and the read marks as its ReadMarks.js keeps them, both the desktop's own
// files shared with the page (lib/sharedjs.py). A story read here stays in its place, dimmed, until another list is
// picked, as in the window; its count goes down at once. New keeps its order meanwhile too (#5485): an open makes the
// computer rank the story's feed higher (rank.py's opens) and the read story's score 0, and the next look (half a minute
// later) sorted New by those, so the cards moved under the reader. The marks are written on the computer (`reader opened`,
// `later` …), which reloads an open Reader window, so the two stay the same.
import { get, post } from "./api.js";

export const FeedOrder = await import("./shared/FeedOrder.js").catch(() => null);
const ReadMarks = await import("./shared/ReadMarks.js").catch(() => null);

export const FETCH_AFTER = 30 * 60;    // seconds: the newest fetch older than this, the view asks for one (as the window's half hour)
export const data = { loaded: false, error: "", feeds: [], items: [], order: [], version: "", fetching: false, offline: false, now: 0 };
const listeners = [];
export function onReader(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(); };

let readNow = {};       // id → true: read here since the list was picked; it stays in New's list, dimmed (shell.qml readNow)
let keepLater = "";     // the story open, read to its end: still in Read later's list until it closes (shell.qml)
let rankAt = null;      // id → score: New's ranking as it was at the first open since the list was picked (#5485);
                        // a story that came after it is ranked by its own score when first seen

export async function load() {
  try {
    const got = await get("/api/reader" + (data.version ? `?since=${data.version}` : ""));
    if (got.error) throw new Error(got.error);
    data.fetching = !!got.fetching;
    data.now = got.now || data.now;     // the computer's time now, with a same answer too: stale() compares with it
    if (!got.same) {
      data.feeds = got.feeds || [];
      data.items = got.items || [];
      data.version = got.version || "";
      data.offline = !!got.offline;
      // The feeds' order is taken when the list comes, not as stories are read: a feed doesn't move meanwhile
      data.order = FeedOrder ? FeedOrder.order(data.feeds) : data.feeds.map(f => f.id);
    }
    data.error = "";
  } catch (e) {
    data.error = data.loaded && !data.error ? "" : (e?.message && !/fetch|network|abort/i.test(e.message) ? e.message
      : "The computer didn't answer");
  }
  data.loaded = true;
  changed();
}

// Try again after an error with nothing to show: loading once more, until load() has the answer
export function reset() { data.loaded = false; data.error = ""; changed(); }

// The list picked anew: what was read meanwhile goes from New, and New is ranked by the scores again
export function freshList() { readNow = {}; keepLater = ""; rankAt = null; }
// The story closed: one read to its end leaves Read later's list now. What was read stays on New, dimmed, in its place,
// as in the window (only a list picked anew drops it): before #5485 it left at the next look and the cards moved up
export function leaveLater() { keepLater = ""; }
export function keepInLater(id) { keepLater = id; }

const rank = x => {
  if (!rankAt) return x.score;
  if (!(x.id in rankAt)) rankAt[x.id] = x.score;
  return rankAt[x.id];
};

export const feed = id => data.feeds.find(f => f.id === id);
export const feedName = id => feed(id)?.title || "";
export const newCount = () => ReadMarks ? ReadMarks.newCount(data.items) : data.items.filter(x => x.score > 0 && !x.read).length;
export const laterCount = () => data.items.filter(x => x.later).length;
export const savedCount = () => data.items.filter(x => x.saved).length;

// New's most important unread story: the home's card says it
export function lead() {
  return data.items.filter(x => x.score > 0 && !x.read).sort((a, b) => b.score - a.score)[0] || null;
}

// The source's stories, as the window's filter(): "new", "later", "saved" or a feed's id
export function stories(source) {
  const items = data.items;
  let list;
  if (source === "new") list = items.filter(x => rank(x) > 0 || readNow[x.id]).sort((a, b) => rank(b) - rank(a));
  else if (source === "saved") list = items.filter(x => x.saved);
  else if (source === "later") list = items.filter(x => x.later || x.id === keepLater).sort((a, b) => (b.later || 0) - (a.later || 0));
  else list = items.filter(x => x.feed === source);
  return list.map(x => readNow[x.id] && !x.read ? { ...x, read: true } : x);
}

// A story opened or picked: read, its feed's count one less at once (ReadMarks.markRead), and `reader opened` on the
// computer, which counts the open for the feed's rank as the window's open does
export function opened(id) {
  if (!rankAt) rankAt = Object.fromEntries(data.items.map(x => [x.id, x.score]));
  readNow[id] = true;
  const marked = ReadMarks?.markRead(data.items, data.feeds, id);
  if (marked) { data.items = marked.items; data.feeds = marked.feeds; }
  changed();
  post("/api/reader/opened", { id }, { quiet: true });       // the demo's answers 409, unsaid
}

// Saved or Read later on or off, shown at once while the computer writes it; back as it was if that fails
export async function setMark(id, key, on) {
  const it = data.items.find(x => x.id === id);
  if (!it) return;
  const was = it[key];
  it[key] = key === "later" ? (on ? Math.floor(Date.now() / 1000) : 0) : on;
  changed();
  const ok = await post(`/api/reader/${on ? "" : "un"}${key === "later" ? "later" : "save"}`, { id });
  if (!ok) { it[key] = was; changed(); }
  return ok;
}

// The newest fetch of any feed is older than the window's half hour: the computer fetches now (readerview.fetch)
export function stale() {
  const newest = Math.max(0, ...data.feeds.map(f => f.fetched || 0));
  return data.feeds.length > 0 && data.now - newest > FETCH_AFTER;
}

export async function fetchNow({ quiet = false } = {}) {
  if (data.fetching) return;
  data.fetching = true;
  changed();
  if (!await post("/api/reader/fetch", undefined, { quiet })) { data.fetching = false; changed(); }
}
