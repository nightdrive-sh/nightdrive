// The home's Today tile (home.js, #4282; its events #4286): tall, the computer's Calendar for today from GET
// /api/calendar/today (#4284), drawn only when the computer has the Calendar plugin. Its title has the day, "Today ·
// Thu 3", its chip the time to the next event ("in 24 min"). A row: the start (or All day), the calendar's colour,
// the title and its length · place under it; past ones dimmed, the one on now marked, all-day ones first; tomorrow's
// after today's under "Tomorrow". Join opens the meeting's link; a tap on a row opens a small sheet with its time,
// place, calendar and Join. The day's sums are todaydata.js's.
// It asks when the page starts, comes back to the front, the computer comes back, and every few minutes (the server
// keeps the answer, so it is cheap), and again past midnight: the clock's tick draws it each half minute, so the
// title, the chip and what has passed follow the time.
// With the computer off: the computer's copy through the Hub, which Nightdrive's iOS app answers from (GET
// /app/calendar/<host>, #4285; its `at` the time it was written), or the page's own last answer if newer; dimmed,
// with "As it was at 14:32" at its foot. Join still works: it is only a link. Without either, a quiet icon (#4391): no
// words about the computer, whose pill's red dot says it.
import { esc, get, sheet, store, subscribe } from "./api.js";
import { tallHtml, put, placeholder } from "./tile.js";
import { icon } from "./icons.js";
import { inApp, onOff, when as seenAt } from "./off.js";
import { line, list, row as smallRow } from "./tilefaces.js";
import * as T from "./todaydata.js";
import { twelveHour } from "./region.js";

const ASK_MS = 5 * 60000;    // asked again this often while the page is open (the server's answer is kept 15 min at most)
const TICK_MS = 30000;       // drawn again this often: the chip, what has passed, the day
const PHONE_ROWS = 6;        // on a phone the tile grows with its rows: at most this many

let answer = null, askedAt = 0, error = "";     // the computer's last answer, when it came, or why it didn't
let off = false, host = "", copy = null;        // the computer off: the Hub's copy ({ ...answer, at })
let shown = [];                                 // the events drawn, by their rows' data-i
const listeners = [];

// home.js draws the tile again on this (a tile's `on`)
export function onToday(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(); };

async function ask() {
  if (off) return;
  askedAt = Date.now();
  try {
    const r = await fetch("/api/calendar/today");
    const a = await r.json().catch(() => ({}));
    if (r.ok) { answer = a; error = ""; } else error = a.error || "Calendar didn't answer";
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

// What to show: the live answer, or with the computer off the newest of the Hub's copy and this page's last answer
function source() {
  if (!off) return answer && { ...answer, at: 0 };
  const mine = answer?.installed ? { ...answer, at: askedAt } : null;
  if (copy && (!mine || copy.at >= mine.at)) return { installed: true, ...copy };
  return mine;
}

// A line's parts ("45 min", a place …) with "·" between them that never ends a line: each part stays whole, its
// separator before it, and one that wraps to a line's start has its separator clipped (today.css .td-parts)
const parts = list => `<span class="td-parts">${list.map((p, i) =>
  `<span class="td-part">${i ? '<i class="sep" aria-hidden="true">·</i>' : ""}<span>${p}</span></span>`).join("")}</span>`;

const colour = c => /^#[0-9a-f]{3,8}$/i.test(c || "") ? c : "var(--primary)";

function row(e, i, joinable) {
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

let chip = "", foot = "";
function body() {
  const src = source();
  chip = "";
  foot = off && src ? `<span class="td-off">${icon("clock", 14)}As it was at ${esc(seenAt(src.at))}</span>` : "";
  shown = [];
  if (!src) return off ? placeholder("calendar") : error ? `<div class="td-empty">${esc(error)}</div>` : "";
  if (!src.installed) return `<div class="td-empty">Calendar isn't on on the computer</div>`;
  const now = new Date(), d = T.day(src, now);
  if (d.next) chip = T.until(d.next.startAt, now);
  shown = [...d.today, ...d.tomorrow];
  const today = d.today.length ? d.today.map((e, i) => row(e, i, !e.past)).join("")
    : `<div class="td-none">Nothing today</div>`;
  const tomorrow = d.tomorrow.length ? `<div class="td-sec">Tomorrow</div>` +
    d.tomorrow.map((e, i) => row(e, d.today.length + i, true)).join("") : "";
  return `<div class="td-rows">${today}${tomorrow}</div>`;
}

// Smaller than its rows whole (#5960): what is on and to come, today's and then tomorrow's. A tap there on an event is its
// sheet as in the rows (their data-i), and anywhere else the day in a sheet, as the page has no calendar of its own
function ahead() {
  const day = T.day(source(), new Date()), n = day.today.length;
  return { all: [...day.today, ...day.tomorrow].map((e, i) => ({ e, i, later: i >= n })).filter(x => !x.e.past), day };
}
// For one event's room: today's with a time, the one on or the next, before those that last the whole day
const first = all => all.find(x => !x.later && !x.e.all_day) || all[0];
const known = () => !!source()?.installed;
function brief() {
  if (!known()) return error && !off ? esc(error) : "";
  const { all } = ahead(), x = first(all.filter(x => !x.later));
  return x ? `<span>${esc(x.e.all_day ? x.e.title : `${T.rowTime(x.e)} ${x.e.title}`)}</span>` : "<span>Nothing today</span>";
}
function face(at) {
  if (!known()) return "";
  const { all, day } = ahead(), left = all.filter(x => !x.later).length;
  if (!all.length) return "";
  const words = off ? `at ${seenAt(source().at)}` : left ? `${left} today` : "Tomorrow", x = first(all), title = e => e.title || "(No title)";
  const next = off || x.later || x.e.all_day ? words : x.e.on ? "Now" : day.next ? T.until(day.next.startAt, new Date()) : words;
  if (at === 2) return line("calendar", "Today", next, `${T.rowTime(x.e)} ${title(x.e)}`, T.rowLine(x.e).join(" · "));
  return list("calendar", `Today · ${T.dayName(new Date())}`, words, all.slice(0, at > 3 ? 4 : 3).map(({ e, i, later }) =>
    smallRow(`<span class="tf-time">${esc(T.rowTime(e))}</span><i class="tf-bar" style="background:${colour(e.color)}"></i>`,
      title(e), at > 3 ? [later && left ? "Tomorrow" : "", ...T.rowLine(e)].filter(Boolean).join(" · ") : "",
      // the day goes on the second line as Tasks' (#5996), and at the end only where a row has none
      at <= 3 && later && left ? "Tomorrow" : "", ` data-i="${i}"`)));
}
function openDay() {
  const s = sheet(`<div class="row"><span class="td-s-title">Today · ${esc(T.dayName(new Date()))}</span>
      <button class="close" aria-label="Close">${icon("x", 18)}</button></div><div class="td-day">${body()}</div>${foot}`, { cls: "small td-sheet" });
  s.el.querySelector(".close").onclick = s.close;
  // The events as they are in it: the tile's own change under it with the clock and the calendar
  const day = s.el.querySelector(".td-day"), own = shown;
  day.onclick = e => tap(e, own);
  day.onkeydown = e => keyed(e, own);
}

// Only whole rows. What goes first when they don't all fit: today's past ones from the earliest (what is on and to
// come matters more), then from the end; a phone's tile grows with its rows, so there at most PHONE_ROWS show.
// Tomorrow's title goes with its last row.
const phone = matchMedia("(max-width: 600px)");
function fit(b) {
  const rows = [...b.querySelectorAll(".td-row")];
  for (const r of rows) r.hidden = false;
  const sec = b.querySelector(".td-sec");
  if (sec) sec.hidden = false;
  const drop = [...rows.filter(r => r.classList.contains("past")),
                ...rows.slice().reverse()];
  const visible = () => rows.filter(r => !r.hidden).length;
  const over = () => phone.matches && !b.parentElement.dataset.at ? visible() > PHONE_ROWS : b.scrollHeight > b.clientHeight + 1;
  while (over() && visible() > 1) {
    const r = drop.shift();
    if (!r) break;
    r.hidden = true;
    if (sec && ![...rows].some(x => !x.hidden && sec.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING)) sec.hidden = true;
  }
}

// A row's sheet: its time, place and calendar, and Join
function open(e) {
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

function tap(e, events = shown) {
  if (e.target.closest(".td-join")) return;        // the link opens by itself
  const r = e.target.closest("[data-i]");
  const ev = r && events[r.dataset.i];
  if (ev) open(ev); else if (e.target.closest(".tile.low")) openDay();
}

function keyed(e, events) {
  if (e.key !== "Enter" && e.key !== " " || !e.target.closest(".td-row, .tile.low") || e.target.closest(".td-join")) return;
  e.preventDefault();
  tap(e, events);
}

// The tile's element is drawn anew when the tiles change (home.js): one observer and one phone listener follow the
// newest, so the old ones' aren't left behind with each (#4781). Its click and key listeners go with it.
let wired = null;
const resized = new ResizeObserver(() => wired && fit(wired.querySelector(".tile-body")));
phone.addEventListener("change", () => wired && fit(wired.querySelector(".tile-body")));
function wire(el) {
  if (wired === el) return;
  wired = el;
  el.addEventListener("click", e => tap(e));
  el.addEventListener("keydown", e => keyed(e));
  resized.disconnect();
  resized.observe(el.querySelector(".tile-body"));
}

export const todayTile = {
  id: "today", name: "Today", size: "tall", icon: "calendar", plugin: "calendar", on: [onToday], brief, face,
  html: () => tallHtml("Today"),
  render: el => {
    if (!askedAt && !off) ask();
    // the title again each time, so it turns at midnight with the clock's tick
    put(el, ".tile-title", `Today · ${T.dayName(new Date())}`);
    const html = body();
    put(el, ".tile-body", html);
    put(el, ".tile-chip", chip);
    put(el, ".tile-foot", foot);
    el.classList.toggle("td-copy", off);
    el.classList.toggle("td-12h", twelveHour());   // a wider time column for "10:00 AM" (today.css)
    // small, the whole of it is the day's button
    const low = el.classList.contains("low");
    if (low) { el.tabIndex = 0; el.setAttribute("role", "button"); el.setAttribute("aria-label", "Today"); }
    else for (const a of ["tabindex", "role", "aria-label"]) el.removeAttribute(a);
    wire(el);
    fit(el.querySelector(".tile-body"));
  },
};
