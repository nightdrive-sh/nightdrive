// What the day has, for the Today view (todayview.js) and the home's tile on a day without events (#6026, protocol.md › Today):
// the computer's review, GET /api/today, which is what the desktop's Today shows, with what was changed here since; its
// parts are todayparts.js's. With the computer off, without its Today plugin or before its first answer, the parts the page
// has itself: the tasks and Inbox (in the app its own copies), and while the computer answers its quick tasks and sessions.
// The review has the mail's senders and subjects: it is kept in the page's memory alone, never on the device.
// It is asked for when the page starts and comes to the front, every few minutes, and with the view open as soon as
// something in it changed: a task, Inbox, what a session asks.
import { sessionsKnown, store, subscribe } from "./api.js";
import { data as inbox, onInbox, seenHere, senderShort } from "./inboxdata.js";
import { hostName, onOff } from "./off.js";
import { data as tasks, edited, isoDay, onTasks } from "./taskdata.js";
import { model, onLive, Order, quickRows, Status } from "./taskstatus.js";
import { onEvents, onlyKept, source as events, trouble } from "./todayevents.js";
import { day as dayOf } from "./todaydata.js";
import * as P from "./todayparts.js";

const ASK_MS = 3 * 60000;        // the desktop's window reads the day again as often (Store.qml refreshMs)
const SOON_MS = 1500;            // a change waits this long for the next: ticking three tasks asks once
let answer = null, error = "", askedAt = 0, asking = false, again = false;
let off = document.body.classList.contains("machine-off"), watched = false, soon = 0;
const listeners = [];
export function onDay(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(); };

async function ask() {
  if (off) return;
  if (asking) { again = true; return; }
  asking = true;
  const came = askedAt = Date.now();
  try {
    // Something changed: not the answer the computer kept from before it
    const r = await fetch(`/api/today${watched || edited.size ? "?fresh=1" : ""}`);
    const got = await r.json().catch(() => ({}));
    if (r.ok) {
      answer = got;
      error = "";
      settle(came);
    } else error = got.error || "Today didn't answer";
  } catch { /* no connection: off.js says so, and the last answer stays */ }
  asking = false;
  changed();
  if (again) { again = false; askSoon(); }
}
function askSoon() {
  clearTimeout(soon);
  soon = setTimeout(ask, SOON_MS);
}

// The tasks changed here that an answer asked for after the change has as they are here: the computer's word counts again
function settle(came) {
  if (!answer.installed) return;
  // a message read here is out of its unread ones: unread there again, it is news
  if (!answer.errors.inbox) for (const [id, at] of seenHere) if (at < came && !answer.inbox.messages.some(m => m.id === id)) seenHere.delete(id);
  const own = ownTasks();
  if (own) for (const [uid, at] of edited) if (at && at < came && P.has(answer, own, uid)) edited.delete(uid);
}

// The view open: it follows the day's changes
export function watch(on) {
  watched = on;
  if (on) ask();
}
export const refresh = () => ask();

const ownTasks = () => {
  const m = tasks.loaded && Status ? model() : null;
  return m && P.ownTasks(m, Status, Order);
};
// The inbox's list, not the archive or a search the Inbox view shows meanwhile: the last such then
let ownInbox = null;
function inboxNow() {
  const { archived, query, scope } = inbox;
  if (inbox.loaded && !archived && !query && !scope.archived && !scope.query) ownInbox = P.ownInbox(inbox.messages, senderShort);
  return ownInbox;
}

// { list: the parts (todayparts.js), day: the events' (todaydata.js), or null, off, desk: the computer's own review, error,
//   at: when each part was read, with the computer off (epoch ms), missing: names of the parts only the computer has }
export function today() {
  const src = onlyKept() ? null : events(), day = src?.installed ? dayOf(src, new Date()) : null;
  const mine = ownTasks(), box = inboxNow();
  const desk = !off && answer?.installed && answer.date === isoDay(new Date());
  let review;
  if (desk) review = P.changed(answer, mine || { tasks: [], needs: [] }, edited, seenHere);
  else {
    review = { ...mine, ...(box ? { inbox: box } : {}) };
    if (!off) {
      const quick = quickRows();
      if (quick) review.quick = P.ownQuick(quick);
      if (sessionsKnown(store.state)) review.sessions = P.ownSessions(store.state.sessions);
    }
  }
  // Suggested, and since done or put on today: it is dealt with
  const taken = n => {
    const t = tasks.tasks.find(x => Number(x.number) === Number(n));
    return !!t && (t.done || !!t.due && t.due.slice(0, 10) <= isoDay(new Date()));
  };
  const calendar = has("events"), noEvents = !off && calendar && !src ? trouble() : "";
  const list = P.parts(day, review, taken, noEvents);
  const at = off ? { events: src?.at, tasks: tasks.sync?.last || store.heardAt, needs: tasks.sync?.last || store.heardAt,
                     inbox: inbox.sync?.last || store.heardAt } : {};
  return { list, day, off, desk, at, host: hostName(), error: off ? "" : error, waiting: !off && (!answer && !error || calendar && !src && !noEvents),
           missing: off ? P.PARTS.filter(p => p.key !== "suggest" && !list.some(x => x.key === p.key) && has(p.key)).map(p => p.name) : [] };
}
// What the computer would have shown, by the plugins of its last state: without Today only its own parts
const has = key => {
  const on = store.state?.plugins || [];
  return key === "events" ? on.includes("calendar") : key === "mail" ? on.includes("today") : true;
};

onOff(isOff => { off = isOff; if (!off) ask(); changed(); });
onEvents(changed);
// Tasks and Inbox tell each look, changed or not: only a new version is a change
let version = "", stamp = "", sessions = "";
onTasks(() => {
  if (tasks.version && version && tasks.version !== version && watched) askSoon();
  version = tasks.version || version;
  changed();
});
onLive(changed);
onInbox(changed);
subscribe(state => {
  const box = state?.inbox?.stamp || "", ses = (state?.sessions || []).map(s => [s.id, s.state, s.done, !!s.asks].join()).join(" ");
  if (watched && stamp && (box !== stamp || ses !== sessions)) askSoon();
  stamp = box;
  sessions = ses;
  if (watched) changed();
});
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && askedAt) ask(); });
setInterval(() => { if (!off && document.visibilityState === "visible" && askedAt && Date.now() - askedAt > ASK_MS) ask(); }, 15000);
// The first one drawn asks (the home's tile)
export const askFirst = () => { if (!askedAt && !off) ask(); };
