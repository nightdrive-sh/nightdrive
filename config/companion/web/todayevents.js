// The day's events for the home's Today tile (tiletoday.js, #4286) and the Today view (todayview.js, #6026): the computer's
// Calendar for today and tomorrow from GET /api/calendar/today (#4284), an event's row and the sheet its tap opens. The
// day's sums are todaydata.js's.
// It asks when the page starts, comes back to the front, the computer comes back, and every few minutes (the server
// keeps the answer, so it is cheap), and again past midnight: the clock's tick tells its listeners each half minute, so
// what has passed follows the time.
// With the computer off: the computer's copy through the Hub, which Nightdrive's iOS app answers from (GET
// /app/calendar/<host>, #4285; its `at` the time it was written), or the page's own last answer if newer.
import { esc, get, sheet, store, subscribe } from "./api.js";
import { icon } from "./icons.js";
import { inApp, onOff } from "./off.js";
import * as T from "./todaydata.js";

const ASK_MS = 5 * 60000;    // asked again this often while the page is open (the server's answer is kept 15 min at most)
const TICK_MS = 30000;       // its listeners draw again this often: the chip, what has passed, the day

const KEEP = "nightdrive.home.events";      // localStorage: { answer, cameAt }, shown as the page opens until the computer answers (#6089)

let answer = null, cameAt = 0, askedAt = 0, error = "";     // the computer's last answer, when it came, or why it didn't
let heard = false;                          // it has answered this load
try {
  const k = JSON.parse(localStorage.getItem(KEEP) || "null");
  if (k?.answer?.from && !T.stale(k.answer)) ({ answer, cameAt } = k);       // today's alone
} catch { /* none kept */ }
function keep() {
  try { localStorage.setItem(KEEP, JSON.stringify({ answer, cameAt })); } catch { /* private mode, full: not kept */ }
}
let off = false, host = "", copy = null;        // the computer off: the Hub's copy ({ ...answer, at })
const listeners = [];

export function onEvents(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(); };

async function ask() {
  if (off) return;
  askedAt = Date.now();
  try {
    const r = await fetch("/api/calendar/today");
    const a = await r.json().catch(() => ({}));
    if (r.ok) { answer = a; cameAt = Date.now(); heard = true; error = ""; keep(); } else error = a.error || "Calendar didn't answer";
  } catch {
    return;                  // no connection: off.js says so, and the last answer stays
  }
  changed();
}

async function askCopy() {
  copy = null;
  if (inApp && host) {
    try {
      const c = await get(`/app/calendar/${encodeURIComponent(host)}`);
      if (c && Array.isArray(c.events) && c.at) copy = c;
    } catch { /* no copy yet */ }
  }
  changed();
}

onOff((isOff, name) => {
  off = isOff;
  host = name || "";
  if (off) askCopy(); else { copy = null; ask(); }
});
// The computer back after a blip too short for off.js: ask again
let wasOnline = false;
subscribe(() => {
  if (store.online && !wasOnline && askedAt) ask();
  wasOnline = store.online;
});
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") ask(); });
setInterval(() => {
  if (!off && (Date.now() - askedAt > ASK_MS || T.stale(answer))) ask();
  changed();
}, TICK_MS);
// The first one drawn asks: a home without the tile (no Calendar) never does
export const askFirst = () => { if (!askedAt && !off) ask(); };
export const trouble = () => error;
// The computer said it can't read them, and there are only those kept from the last opening: the tile shows them, the
// Today view says so instead (todaydesk.js)
export const onlyKept = () => !off && !!error && !heard;

// What to show: the live answer, or with the computer off the newest of the Hub's copy and this page's last answer
export function source() {
  if (!off) return answer && { ...answer, at: 0 };
  const mine = answer?.installed ? { ...answer, at: cameAt } : null;
  if (copy && (!mine || copy.at >= mine.at)) return { installed: true, ...copy };
  return mine;
}

// A line's parts ("45 min", a place …) with "·" between them that never ends a line: each part stays whole, its
// separator before it, and one that wraps to a line's start has its separator clipped (today.css .td-parts)
const parts = list => `<span class="td-parts">${list.map((p, i) =>
  `<span class="td-part">${i ? '<i class="sep" aria-hidden="true">·</i>' : ""}<span>${p}</span></span>`).join("")}</span>`;

export const colour = c => /^#[0-9a-f]{3,8}$/i.test(c || "") ? c : "var(--primary)";

export function eventRow(e, i, joinable) {
  const url = joinable ? T.joinUrl(e) : "";
  // the one on now: "Now · until 14:00 · Room 4" in place of its length (an all-day one is on all day: not marked)
  const now = e.on && !e.all_day;
  const line = (now ? ["<b>Now</b>", `until ${esc(T.clock(e.endAt))}`, ...(e.location ? [esc(e.location)] : [])]
                    : T.rowLine(e).map(esc));
  return `<div class="td-row${e.past ? " past" : ""}${now ? " on" : ""}" data-i="${i}" role="button" tabindex="0">
    <span class="td-time">${esc(T.rowTime(e))}</span><i class="td-bar" style="background:${colour(e.color)}"></i>
    <div class="td-main"><div class="td-title">${esc(e.title || "(No title)")}</div>
      ${line.length ? `<div class="td-line">${parts(line)}</div>` : ""}</div>
    ${url ? `<a class="td-join" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${icon("video", 14)}Join</a>` : ""}
  </div>`;
}

// A row's sheet: its time, place and calendar, and Join
export function openEvent(e) {
  const url = T.joinUrl(e);
  const fact = (ic, text) => text ? `<div class="td-fact">${icon(ic, 16)}<span>${text}</span></div>` : "";
  const s = sheet(`<div class="row"><i class="td-bar" style="background:${colour(e.color)}"></i>
      <span class="td-s-title">${esc(e.title || "(No title)")}</span>
      <button class="close" aria-label="Close">${icon("x", 18)}</button></div>
    ${fact("clock", parts([...T.when(e).split(" · ").map(esc), ...(e.on && !e.all_day ? ["<b>Now</b>"] : [])]))}
    ${fact("map-pin", esc(e.location || ""))}
    ${fact("calendar", esc(e.calendar_name || ""))}
    ${url ? `<div class="row"><a class="pill main td-s-join" href="${esc(url)}" target="_blank" rel="noopener noreferrer">
      Join${e.meeting.service ? ` on ${esc(e.meeting.service)}` : ""}</a></div>` : ""}`, { cls: "small td-sheet" });
  s.el.querySelector(".close").onclick = s.close;
  s.el.querySelector(".td-s-join")?.addEventListener("click", () => s.close());
}
