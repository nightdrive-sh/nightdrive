// OpenStreetMap's opening_hours, and the time zone of a place for whether it is open now (#6020): plugins/maps/lib/hours.py and zone.py
// in the page's words, which say why each thing is so. maps_same_test.py runs both on the same hours: change them together.
// Pure, so it runs in node. A day here is a Date whose UTC parts are the place's own clock.
const DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
const LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAY = "(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)", MONTH = `(?:${MONTHS.join("|")})`;
const TIME = "\\d{1,2}:\\d\\d\\s*-\\s*\\d{1,2}:\\d\\d";
const DATES = `${MONTH}(?:\\s+\\d{1,2})?(?:\\s*-\\s*(?:${MONTH}(?:\\s+\\d{1,2})?|\\d{1,2}))?`;
const RULE = new RegExp(`^(?<dates>${DATES}(?:\\s*,\\s*${DATES})*)?\\s*:?\\s*(?<days>${DAY}(?:\\s*-\\s*${DAY})?(?:\\s*,\\s*${DAY}(?:\\s*-\\s*${DAY})?)*)?` +
                        `\\s*:?\\s*(?<what>${TIME}(?:\\s*,\\s*${TIME})*|off|closed|open)?$`);
const SPAN = new RegExp(`^(${MONTH})(?:\\s+(\\d+))?(?:\\s*-\\s*(?:(${MONTH})(?:\\s+(\\d+))?|(\\d+)))?$`);
// A comma after a time and before a day adds a rule. Marked with a line break first: older Safaris have no lookbehind
const MORE = new RegExp(`(\\d\\d:\\d\\d)\\s*,\\s*(?=${DAY}|${MONTH})`, "g");
const DAY_MS = 86400000, WEEK = 7 * 1440;

const dates = text => text.split(/\s*,\s*/).map(part => {
  const a = SPAN.exec(part), from = MONTHS.indexOf(a[1]) + 1, to = a[3] ? MONTHS.indexOf(a[3]) + 1 : from;
  return [from * 100 + +(a[2] || 1), to * 100 + (+(a[4] || a[5] || (a[3] ? 0 : a[2]) || 0) || 31)];
});
function days(text) {
  const out = new Set();
  for (const part of text.split(/\s*,\s*/)) {
    const ends = part.split(/\s*-\s*/);
    if (ends.length === 2 && !ends.every(d => DAYS.includes(d))) throw new Error(part);
    if (!DAYS.includes(ends[0])) continue;
    const last = DAYS.indexOf(ends.at(-1));
    let i = DAYS.indexOf(ends[0]);
    out.add(i);
    while (i !== last) out.add(i = (i + 1) % 7);
  }
  return out;
}
function spans(what) {
  if (what === "off" || what === "closed") return [];
  if (!what || what === "open") return [[0, 1440]];
  return [...what.matchAll(/(\d+):(\d\d)\s*-\s*(\d+):(\d\d)/g)].map(([, h1, m1, h2, m2]) => {
    const a = h1 * 60 + +m1, b = h2 * 60 + +m2;
    if (m1 > 59 || m2 > 59 || a >= 1440 || b > 2880) throw new Error(what);
    return [a, b > a ? b : b + 1440];
  });
}
export function parse(raw) {
  const text = raw.replaceAll("–", "-").replaceAll("24/7", "Mo-Su 00:00-24:00"), out = [];
  try {
    for (const part of text.split(";").map(p => p.trim()).filter(Boolean)) {
      for (const [i, one] of part.replace(MORE, "$1\n").split("\n").entries()) {
        const m = RULE.exec(one.trim())?.groups;
        if (!m || !(m.dates || m.days || m.what)) return null;
        out.push({ dates: m.dates ? dates(m.dates) : null, days: m.days ? days(m.days) : null, spans: spans(m.what), adds: i > 0 });
      }
    }
  } catch { return null; }
  return out.length ? out : null;
}

const weekday = d => (d.getUTCDay() + 6) % 7;
function on(rules, day) {
  const at = (day.getUTCMonth() + 1) * 100 + day.getUTCDate();
  let all = [];
  for (const r of rules) {
    if (r.days && !r.days.has(weekday(day))) continue;
    if (r.dates && !r.dates.some(([a, b]) => a <= b ? a <= at && at <= b : at >= a || at <= b)) continue;
    all = r.adds && r.spans.length ? [...all, ...r.spans] : r.spans;
  }
  return [...all].sort((x, y) => x[0] - y[0] || x[1] - y[1]);
}
function holiday(day) {
  const year = day.getUTCFullYear(), a = year % 19, b = Math.floor(year / 100), c = year % 100, div = (x, y) => Math.floor(x / y);
  const h = (19 * a + b - div(b, 4) - div(b - div(b + 8, 25) + 1, 3) + 15) % 30;
  const k = (32 + 2 * (b % 4) + 2 * div(c, 4) - h - c % 4) % 7, n = h + k - 7 * div(a + 11 * h + 22 * k, 451) + 114;
  const past = (day - Date.UTC(year, div(n, 31) - 1, n % 31 + 1)) / DAY_MS;
  return [1224, 1225, 1226, 1231, 101].includes((day.getUTCMonth() + 1) * 100 + day.getUTCDate()) || past >= -2 && past <= 1;
}
const two = n => String(n).padStart(2, "0");
const clock = m => m === 1440 ? "24:00" : `${two(Math.floor(m / 60) % 24)}:${two(m % 60)}`;

function state(rules, now, first) {
  const runs = [];
  for (let d = -2; d < 9; d++) {
    for (let [a, b] of on(rules, new Date(+first + d * DAY_MS))) {
      a += d * 1440; b += d * 1440;
      const last = runs.at(-1);
      if (last && a <= last[1]) last[1] = Math.max(last[1], b); else runs.push([a, b]);
    }
    runs.sort((x, y) => x[0] - y[0]);
  }
  const at = now.getUTCHours() * 60 + now.getUTCMinutes(), inside = runs.find(r => r[0] <= at && at < r[1]);
  const turn = inside ? inside[1] : runs.find(r => r[0] > at)?.[0];
  if (turn === undefined || turn - at > WEEK) return { open: !!inside, always: !!inside, time: "", days: 0, changes: 0 };
  return { open: !!inside, always: false, time: clock(turn % 1440), days: Math.floor(turn / 1440), changes: (turn - at) * 60 - now.getUTCSeconds() };
}

// The clock at a zone, as a Date whose UTC parts are it; null for a zone the browser doesn't know
export function clockAt(zone, when) {
  try {
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric",
      hour: "numeric", minute: "numeric", second: "numeric" }).formatToParts(when).map(x => [x.type, +x.value]));
    return new Date(Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second));
  } catch { return null; }
}
const CLEAR = 3, CLOSE = 0.6, FAR = 10;
// zone.py's of(): the nearest of the country's zone cities, "" where another time's is about as near
export function zoneOf(cc, lat, lng, zones, when) {
  const far = ([, a, b]) => Math.hypot(a - lat, ((((b - lng + 180) % 360) + 360) % 360 - 180) * Math.cos(lat * Math.PI / 180));
  const near = (zones[cc] || []).map(z => [far(z), z[0], clockAt(z[0], when)]).sort((x, y) => x[0] - y[0]);
  if (!near.length || near.some(z => !z[2])) return "";
  const other = near.find(z => +z[2] !== +near[0][2]);
  return !other || other[0] >= CLEAR * near[0][0] && (near[0][0] <= CLOSE || other[0] >= FAR) ? near[0][1] : "";
}

// The card's: { raw, now, week, holiday }, null without hours
export function read(raw, cc, lat, lng, zones, when = new Date()) {
  raw = raw.trim();
  if (!raw) return null;
  const rules = parse(raw);
  if (!rules) return { raw, now: null, week: null, holiday: false };
  const zone = zoneOf(cc, lat, lng, zones, when), now = zone ? clockAt(zone, when) : null;
  const here = now || new Date(when - when.getTimezoneOffset() * 60000);
  const first = new Date(Date.UTC(here.getUTCFullYear(), here.getUTCMonth(), here.getUTCDate()));
  const week = [...Array(7)].map((_, i) => new Date(+first + i * DAY_MS))
    .map(day => ({ day: LONG[weekday(day)], spans: on(rules, day).map(([a, b]) => [clock(a), clock(b)]) }));
  const said = now && state(rules, now, first);
  return { raw, now: said, week, holiday: holiday(first) && !said?.always };
}
