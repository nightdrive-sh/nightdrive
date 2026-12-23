// Podcasts' data on the page (#5741, protocol.md › Podcasts): the subscriptions, New episodes, Up Next and what plays
// (/api/podcasts: in the iOS app its own copy through the Hub, in a browser the computer's), the changes made to them,
// and the app's own player through the bridge's `window.nightdrive.podcasts` (bridge 8: play, resume, pause, toggle,
// seek, skip, look; its state comes back as the "nightdrive-podcasts" event). A browser has no player: the view lists,
// reads and changes there, and plays nothing.
import { get, post, toast } from "./api.js";

export const bridge = window.nightdrive?.version >= 8 ? window.nightdrive.podcasts || null : null;
export const data = { loaded: false, error: "", host: "", podcasts: [], new: [], queue: [], now: null, downloads: {}, coming: {},
                      settings: null, offline: false, fetching: false, sync: null };
export const pages = new Map();         // {podcast's id: its page, with its episodes}, those opened since the page loaded
// The app's player: the episode its sound is of, where it is and how long that is
export const live = { id: "", playing: false, loading: false, at: 0, length: 0 };

const listeners = [], tickers = [];
export function onPodcasts(fn) { listeners.push(fn); }
export function onPlace(fn) { tickers.push(fn); }       // only the place moved: twice a second while it plays
const tell = () => { for (const fn of listeners) fn(); };

let page = "", asked = 0, newest = "";   // newest: the page that came with the latest look, as new as the lists
export function showing(pid) { page = pid; }            // the podcast whose page is open: it comes along
export const current = pid => !pid || newest === pid;

export async function load() {
  const mine = ++asked, pid = page;
  try {
    const got = await get("/api/podcasts" + (pid ? `?page=${encodeURIComponent(pid)}` : ""));
    if (mine !== asked) return;         // a later look is on its way: this one may be from before a change
    if (got.error) throw new Error(got.error);
    if (got.page) pages.set(got.page.id, got.page);
    newest = got.page?.id || "";
    Object.assign(data, { downloads: {}, coming: {}, settings: null, offline: false, fetching: false, sync: null }, got, { error: "" });
    delete data.page;
  } catch (e) {
    if (mine !== asked) return;
    data.error = e instanceof TypeError || e.name === "TimeoutError" ? "The computer didn't answer" : e.message;
  }
  data.loaded = true;
  tell();
}

// Many changes at once (a sync, downloads) are one look
let soon = 0;
export function loadSoon() {
  clearTimeout(soon);
  soon = setTimeout(load, 150);
}

// A change (POST /api/podcasts/act); true once made, and the lists are asked for again
export async function act(what, fields = {}) {
  const ok = await post("/api/podcasts/act", { do: what, ...fields });
  await load();
  return ok;
}

// An answer that isn't ok is thrown with its words
async function asks(path) {
  const r = await fetch(path);
  const got = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(got.error || `It didn't work (${r.status})`);
  return got;
}
export const search = async words => (await asks("/api/podcasts/search?q=" + encodeURIComponent(words))).found || [];
// A podcast by its feed's address, its Apple address or its id: read, so that its page can be shown. Its id
export const look = async ref => (await asks("/api/podcasts/look?of=" + encodeURIComponent(ref))).id;

export const cover = url => url ? "/api/podcasts/cover?of=" + encodeURIComponent(url) : "";
export const podcastOf = id => id.split("/")[0];

// An episode as it is now, wherever it is listed; `was` when it is in no list any more
export function fresh(was) {
  const id = was?.id;
  // A page opened earlier is older than the lists: only the latest look's goes before them
  const pid = podcastOf(id || ""), items = pages.get(pid)?.items;
  const lists = [newest === pid && items, data.new, data.queue, data.now && [data.now], items];
  for (const l of lists) { const e = l && l.find(x => x.id === id); if (e) return e; }
  return was;
}

// MARK: What plays

if (bridge) {
  addEventListener("nightdrive-podcasts", e => {
    const { error = "", changed = false, ...s } = e.detail || {};
    const was = `${live.id} ${live.playing} ${live.loading}`;
    Object.assign(live, s);
    if (error) toast(error, /^It plays on/.test(error) ? false : true);
    if (changed) loadSoon();
    if (`${live.id} ${live.playing} ${live.loading}` !== was) { tell(); loadSoon(); } else for (const fn of tickers) fn();
  });
  bridge.look();
}

export const plays = e => live.playing && !!e && e.id === live.id;
const paused = e => !!e && e.id === live.id && !live.playing;
// Where an episode is: the player's word for the one it has (the app gives the saved place while it is paused)
export const place = e => plays(e) || paused(e) && data.now?.id === e.id ? live.at : e?.place || 0;
export const secs = e => e && e.id === live.id && live.length ? live.length : e?.secs || 0;
export const here = e => data.downloads[e.id] != null;
// Offline only what is on the device plays
export const playable = e => !!bridge && (!data.offline || here(e));
// The device what plays plays on, when that isn't this one: its place was saved there a moment ago (Player.qml's rule)
export const elsewhere = () => {
  const e = data.now;
  return !live.playing && e && !e.played && e.by && e.by !== data.host && Date.now() - e.at < 90000 ? e.by : "";
};

export function toggle(e) {
  if (!bridge) return;
  if (plays(e)) return bridge.pause();
  if (!playable(e)) return toast("Offline: only the downloaded ones play", true);
  bridge.play(e.id);
}

// MARK: Words (plugins/podcasts/app/Words.js: the same on the computer's window)

export function clock(s) {
  s = Math.max(0, Math.round(s || 0));
  const two = n => String(n).padStart(2, "0"), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? h + ":" + two(m) : m) + ":" + two(s % 60);
}
export function span(s) {
  const m = Math.max(1, Math.round(s / 60));
  return m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "");
}
export const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
export function day(at, now = new Date()) {
  if (!at) return "No date";
  const d = new Date(at * 1000), start = x => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const days = Math.round((start(now) - start(d)) / 864e5);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return d.toLocaleDateString("en-GB", { weekday: "long" });
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", ...(d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }) });
}
export function left(e) {
  const at = place(e), s = secs(e);
  if (e.played && !(at > 0)) return "Played";
  return at > 0 && s ? span(Math.max(0, s - at)) + " left" : s ? span(s) : "";
}
