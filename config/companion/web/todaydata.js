// The Today tile's day (tiletoday.js, #4286), without the page: which events are today's and tomorrow's, which have
// passed, which is on, the chip to the next one and each row's words. Pure, so todaytile_test.py runs it in node.
// The events are /api/calendar/today's (protocol.md › Calendar): start and end local "YYYY-MM-DDTHH:MM", or the day
// for an all-day one, whose end is its last day.

const pad = n => String(n).padStart(2, "0");
export const isoDay = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const addDays = (day, n) => {
  const [y, m, d] = day.split("-").map(Number);
  return isoDay(new Date(y, m - 1, d + n));
};

// A local "YYYY-MM-DDTHH:MM" (or a day: its midnight) as a Date
export function local(s) {
  const [y, m, d] = s.slice(0, 10).split("-").map(Number);
  const [h, mi] = s.length > 10 ? s.slice(11, 16).split(":").map(Number) : [0, 0];
  return new Date(y, m - 1, d, h, mi);
}

// "09:30" in the device's way, 24 h where it is (the page's other times do the same: off.js when)
export const clock = d => d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

// "45 min", "1 h", "1 h 30 min"
export function length(minutes) {
  const m = Math.max(0, Math.round(minutes));
  if (m < 60) return `${m} min`;
  return m % 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m / 60} h`;
}

// The chip's "in 24 min", "in 2 h", "in 1 h 5 min": how long until a start
export const until = (start, now) => `in ${length(Math.max(1, Math.ceil((start - now) / 60000)))}`;

// Only a web address may be a Join link: a calendar's text could hold anything
export const joinUrl = e => /^https?:\/\//i.test(e?.meeting?.url || "") ? e.meeting.url : "";

// An event with what the tile needs: when it starts and ends as Dates (an all-day one: its days' midnights, the end
// the morning after its last), and whether it has passed or is on at `now`
function timed(e, now) {
  const start = local(e.start);
  const end = e.all_day ? local(addDays(e.end || e.start, 1)) : local(e.end || e.start);
  return { ...e, startAt: start, endAt: end, past: end <= now, on: start <= now && now < end };
}

// The day's rows from an answer: { today, tomorrow, next, day }. Today's are the events on any part of today (one
// begun yesterday too), all-day first, then by start; tomorrow's those that begin tomorrow. Worked out from `now`,
// not the answer's own `from`, so an answer from before midnight still gives the new day its events (its tomorrow
// becomes today) until it is asked again (stale says when). next: today's first one still to start, for the chip.
export function day(answer, now = new Date()) {
  const today = isoDay(now), tomorrow = addDays(today, 1);
  const dayStart = local(today), dayEnd = local(tomorrow);
  const all = (answer?.events || []).map(e => timed(e, now));
  const order = (a, b) => (b.all_day - a.all_day) || (a.startAt - b.startAt);
  const todays = all.filter(e => e.startAt < dayEnd && e.endAt > dayStart).sort(order);
  const tomorrows = all.filter(e => e.start.slice(0, 10) === tomorrow).sort(order);
  const next = todays.find(e => !e.all_day && e.startAt > now) || null;
  return { day: today, today: todays, tomorrow: tomorrows, next };
}

// The answer is for another day than now's (the page was left open over midnight): ask again
export const stale = (answer, now = new Date()) => !!answer?.from && answer.from !== isoDay(now);

// A row's time column: its start, or "All day"
export const rowTime = e => e.all_day ? "All day" : clock(e.startAt);

// A row's second line: its length and its place ("30 min · Room 4"); an all-day one only its place, or its days
export function rowLine(e) {
  const parts = [];
  if (e.all_day) {
    if (e.end && e.end !== e.start) parts.push(`until ${dayName(local(e.end))}`);
  } else {
    parts.push(length((e.endAt - e.startAt) / 60000));
  }
  if (e.location) parts.push(e.location);
  return parts;
}

// "Thu 3", as the tile's title has the day
export const dayName = d => `${d.toLocaleDateString("en", { weekday: "short" })} ${d.getDate()}`;

// The sheet's when: "Thu 3 · 14:00–15:00 (1 h)", "Thu 3 · All day", "Thu 3 – Sat 5 · All day"
export function when(e) {
  if (e.all_day) {
    const last = local(e.end || e.start);
    return `${dayName(e.startAt)}${e.end && e.end !== e.start ? ` – ${dayName(last)}` : ""} · All day`;
  }
  const sameDay = isoDay(e.startAt) === isoDay(e.endAt) || +e.endAt === +local(isoDay(e.endAt)) && e.endAt - e.startAt <= 86400000;
  const end = sameDay ? clock(e.endAt) : `${dayName(e.endAt)} ${clock(e.endAt)}`;
  return `${dayName(e.startAt)} · ${clock(e.startAt)}–${end} (${length((e.endAt - e.startAt) / 60000)})`;
}
