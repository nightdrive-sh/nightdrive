// The home's Today tile (home.js, #4282; its events #4286): tall, the computer's Calendar for today (todayevents.js has the
// events, their rows and what a tap on one opens). Its title has the day, "Today · Thu 3", its chip the time to the next
// event ("in 24 min"). A row: the start (or All day), the calendar's colour, the title and its length · place under it; past
// ones dimmed, the one on now marked, all-day ones first; tomorrow's after today's under "Tomorrow". Join opens the
// meeting's link, a tap on a row a small sheet of the event, and anywhere else the Today view (todayview.js, #6026).
// On a day without events it says what else the day has ("5 tasks · 2 unread", todaydesk.js), as the view would show it.
// It is there with the computer's Calendar plugin or its Today.
// With the computer off: the events as last read (todayevents.js), dimmed, with "As it was at 14:32" at the foot. Join still
// works: it is only a link. Without them, a quiet icon (#4391): no words about the computer, whose pill's red dot says it.
import { esc, store } from "./api.js";
import { tallHtml, put, placeholder } from "./tile.js";
import { icon } from "./icons.js";
import { onOff, when as seenAt } from "./off.js";
import { line, list, row as smallRow } from "./tilefaces.js";
import { came, waiting } from "./tilewait.js";
import * as T from "./todaydata.js";
import { askFirst as askDay, onDay, today } from "./todaydesk.js";
import { askFirst, colour, eventRow, onEvents, openEvent, source, trouble } from "./todayevents.js";
import { words } from "./todayparts.js";
import { openToday } from "./todayview.js";
import { twelveHour } from "./region.js";

const PHONE_ROWS = 6;        // on a phone the tile grows with its rows: at most this many

let off = false;
onOff(isOff => { off = isOff; });
let shown = [];                                 // the events drawn, by their rows' data-i
const has = plugin => (store.state?.plugins || []).includes(plugin);

// What the day has besides events, for a day with none
const restWords = () => words(today().list.filter(p => p.key !== "events")) || "Nothing today";
const rest = () => esc(restWords());

let chip = "", foot = "";
function body() {
  const src = source();
  chip = "";
  foot = off && src ? `<span class="td-off">${icon("clock", 14)}As it was at ${esc(seenAt(src.at))}</span>` : "";
  shown = [];
  // (with Today and no Calendar there: the rest alone)
  if (src ? !src.installed : !has("calendar")) return `<div class="td-none">${rest()}</div>`;
  if (!src) return off ? placeholder("calendar") : trouble() ? `<div class="td-empty">${esc(trouble())}</div>` : waiting("today");
  came("today");
  const now = new Date(), d = T.day(src, now);
  if (d.next) chip = T.until(d.next.startAt, now);
  shown = [...d.today, ...d.tomorrow];
  const today = d.today.length ? d.today.map((e, i) => eventRow(e, i, !e.past)).join("")
    : `<div class="td-none">${rest()}</div>`;
  const tomorrow = d.tomorrow.length ? `<div class="td-sec">Tomorrow</div>` +
    d.tomorrow.map((e, i) => eventRow(e, d.today.length + i, true)).join("") : "";
  return `<div class="td-rows">${today}${tomorrow}</div>`;
}

// Smaller than its rows whole (#5960): what is on and to come, today's and then tomorrow's. A tap there on an event is its
// sheet as in the rows (their data-i)
function ahead() {
  const day = T.day(source(), new Date()), n = day.today.length;
  return { all: [...day.today, ...day.tomorrow].map((e, i) => ({ e, i, later: i >= n })).filter(x => !x.e.past), day };
}
// For one event's room: today's with a time, the one on or the next, before those that last the whole day
const first = all => all.find(x => !x.later && !x.e.all_day) || all[0];
const known = () => !!source()?.installed;
function brief() {
  if (!known()) return trouble() && !off ? esc(trouble()) : has("calendar") && !source() ? "" : `<span>${rest()}</span>`;
  const { all } = ahead(), x = first(all.filter(x => !x.later));
  return x ? `<span>${esc(x.e.all_day ? x.e.title : `${T.rowTime(x.e)} ${x.e.title}`)}</span>` : `<span>${rest()}</span>`;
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

const title = at => at > 2 ? `Today · ${T.dayName(new Date())}` : "Today";
const status = () => source() || !has("calendar") ? { empty: restWords() } : { failed: off || trouble() };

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

// An event's own sheet; its Join is a link, which opens by itself. False: the rest of the tile, the view
function tap(e) {
  if (e.target.closest(".td-join")) return true;
  const ev = shown[e.target.closest("[data-i]")?.dataset.i];
  if (ev) openEvent(ev);
  return !!ev;
}

// The tile's element is drawn anew when the tiles change (home.js): one observer and one phone listener follow the
// newest, so the old ones' aren't left behind with each (#4781)
let wired = null;
const resized = new ResizeObserver(() => wired && fit(wired.querySelector(".tile-body")));
phone.addEventListener("change", () => wired && fit(wired.querySelector(".tile-body")));
function wire(el) {
  if (wired === el) return;
  wired = el;
  resized.disconnect();
  resized.observe(el.querySelector(".tile-body"));
}

export const todayTile = {
  id: "today", name: "Today", size: "tall", icon: "calendar", app: "today", open: () => openToday(), on: [onEvents, onDay], tap, brief, face, status, title,
  when: () => has("calendar") || has("today"),
  html: () => tallHtml("Today"),
  render: el => {
    askFirst();
    askDay();
    // the title again each time, so it turns at midnight with the clock's tick
    put(el, ".tile-title", `Today · ${T.dayName(new Date())}`);
    const html = body();
    put(el, ".tile-body", html);
    put(el, ".tile-chip", chip);
    put(el, ".tile-foot", foot);
    el.classList.toggle("td-copy", off);
    el.classList.toggle("td-12h", twelveHour());   // a wider time column for "10:00 AM" (today.css)
    wire(el);
    fit(el.querySelector(".tile-body"));
  },
};
