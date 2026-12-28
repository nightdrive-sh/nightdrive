// The Today view's cards and rows as HTML (#6026), as the desktop's SectionCard and ItemRow draw them: a part's heading with
// its icon and count, its first rows and Show all, or the part whole. A tap is told by data-part and data-i (the row's place
// in its part), data-show (a part whole) and data-go. A mail's row is no button: Companion has no Mail to open it in.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { when } from "./inbox.js";
import { when as seenAt } from "./off.js";
import { data as tasks, dueLabel } from "./taskdata.js";
import { eventRow } from "./todayevents.js";
import { PlainLine } from "./taskstatus.js";
import { suggested } from "./todaytask.js";

const FEW = 5;          // rows a card shows (Store.qml overviewMax)

const by = (...words) => words.filter(Boolean).join(" · ");
const number = t => t.number ? `#${t.number}` : "";
const text = (title, sub, at = "") => `<span class="tv-text"><span class="tv-title"><b>${esc(title)}</b>${at ? `<em>${esc(at)}</em>` : ""}</span>${sub ? `<span class="tv-sub">${sub}</span>` : ""}</span>`;
const open = (part, i, inside, lead = "") => `<button class="tv-open" data-part="${part}" data-i="${i}">${lead}${inside}</button>`;
const act = (what, part, i, label, inside, cls = "") => `<button class="${cls}" data-act="${what}" data-part="${part}" data-i="${i}" aria-label="${esc(label)}">${inside}</button>`;
const line = (inside, id = "") => `<div class="tv-row"${id ? ` data-uid="${esc(id)}"` : ""}>${inside}</div>`;

// ✓ at its left as in Tasks, its days at its right
const tick = (part, i, t) => act("done", part, i, `Mark ${number(t) || t.title} done`, '<span class="ring"></span>', "tk-mark tk-tick");
const taskRow = (part, i, t, sub) => line(tick(part, i, t) + open(part, i, text(t.title, sub)) +
  act("move", part, i, `Move ${number(t) || t.title} to another day`, glyph("calendar-clock"), "tv-act"), t.id);

const NEEDS = { waiting: t => `<i class="tv-accent">${esc(`Waits for you: ${PlainLine ? PlainLine.line(t.why) : t.why}`)}</i>`, plan: () => "A plan to accept", ready: () => "Ready to look at" };
const SESSION = { asking: '<i class="tv-accent">Asks you something</i>', waiting: "Waiting for you", done: '<i class="tv-ok">Done</i>' };

const ROW = {
  // A late one's day first: what its other button would move
  tasks: (t, i) => taskRow("tasks", i, t, by(t.overdue && `<i class="tv-late">${esc(dueLabel(t.due))}</i>`, esc(t.list || ""), number(t))),
  needs: (t, i) => taskRow("needs", i, t, by(NEEDS[t.state]?.(t), number(t))),
  quick: (q, i) => line(open("quick", i, text(q.title, esc(q.source || "")), glyph(q.icon, "tv-lead") || glyph(q.kind === "step" ? "list-checks" : "bell", "tv-lead"))),
  suggest: (s, i) => line((suggested(s.task) ? tick("suggest", i, { number: s.task }) : '<span class="tk-mark"></span>') + open("suggest", i, text(s.title, by(esc(s.why), `#${s.task}`))) +
    (suggested(s.task) ? act("today", "suggest", i, `Put #${s.task} on today`, `${glyph("sun")}<span>Today</span>`, "pill tint tv-put") : "")),
  mail: m => line(`<div class="tv-still">${text(m.subject || "(no subject)", esc(m.authors), when(m.date))}</div>`),
  inbox: (m, i) => line(open("inbox", i, text(m.title, esc(m.from || ""), when(m.at)))),
  sessions: (s, i) => line(open("sessions", i, text(s.name, SESSION[s.status] || ""))),
};
const event = (e, i, later) => eventRow(e, i, later || !e.past);

const more = (words, at) => `<button class="tv-more" ${at}>${words}${icon("chevron-right", 16)}</button>`;
const note = (words, cls = "") => `<p class="tv-note${cls}">${esc(words)}</p>`;

// What a part's own view leaves to its app: Mail's and Inbox's rows are the newest few
function rest(p) {
  const n = p.total - p.rows.length;
  if (n <= 0) return "";
  return p.key === "inbox" ? more(`${n} more in Inbox`, 'data-go="inbox"') : note(`${n} more in Mail, on the computer`);
}
const count = n => n ? `<span class="tv-count">${n}</span>` : "";
const events = n => `${n} event${n === 1 ? "" : "s"}`;
// With the computer off: when it was read
const read = (d, p) => d.off && d.at[p.key] ? `<div class="tv-at">${icon("clock", 14)}As it was at ${esc(seenAt(d.at[p.key]))}</div>` : "";

function card(d, p) {
  const cut = p.rows.length > FEW, rows = p.rows.slice(0, FEW), later = p.key === "events" ? d.day?.tomorrow.length : 0;
  return `<section class="tv-card${d.off ? " old" : ""}" data-card="${p.key}">
    <button class="tv-head" data-show="${p.key}">${glyph(p.glyph)}<h3>${p.name}</h3>${count(p.count)}</button>
    <div class="tv-rows">${rows.map((r, i) => p.key === "events" ? event(r, i) : ROW[p.key](r, i)).join("")}</div>
    ${p.error ? note(`Couldn't read it: ${p.error}`, " bad") : ""}
    ${cut ? more(`Show all ${p.total}`, `data-show="${p.key}"`) : rest(p)}
    ${later ? more(`Tomorrow: ${events(later)}`, `data-show="events"`) : ""}${read(d, p)}</section>`;
}

// Every part with something in it, and what isn't there. Nothing at all is said in a line
export function overviewHtml(d) {
  const cards = d.list.filter(p => p.rows.length || p.total || p.error || p.key === "events" && d.day?.tomorrow.length);
  const some = cards.some(p => p.rows.length || p.total || p.error);
  const lines = [];
  if (!some && d.waiting) lines.push(note("Reading the day…"));
  else if (!some && d.off && !tasks.loaded) lines.push(note("Nothing of the day is kept here yet."));
  else if (!some) lines.push(`<div class="tv-clear">${glyph("sun")}<p>A clear day. Nothing waits for you.</p></div>`);
  const foot = [d.error && note(`Couldn't read the whole day: ${d.error}`, " bad"),
                d.missing.length && note(`${d.host} is off. ${d.missing.join(", ").replace(/, ([^,]*)$/, " and $1")} show${d.missing.length === 1 ? "s" : ""} once it is on.`)];
  return `${lines.join("")}<div class="tv-grid">${cards.map(p => card(d, p)).join("")}</div>${foot.filter(Boolean).join("")}`;
}

// A part whole; Calendar's has tomorrow under today
export function partHtml(d, key) {
  const p = d.list.find(x => x.key === key);
  const rows = p.key === "events" ? p.rows.map((e, i) => event(e, i)) : p.rows.map(ROW[key]);
  const tomorrow = p.key === "events" && d.day ? d.day.tomorrow : [];
  return `<section class="tv-card whole${d.off ? " old" : ""}"><div class="tv-rows">${rows.join("")}</div>
    ${p.error ? note(`Couldn't read it: ${p.error}`, " bad") : rows.length ? rest(p) : note(p.none)}
    ${tomorrow.length ? `<div class="td-sec">Tomorrow</div><div class="tv-rows">${tomorrow.map((e, i) => event(e, p.rows.length + i, true)).join("")}</div>` : ""}${read(d, p)}</section>`;
}
