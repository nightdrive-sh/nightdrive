// What each app's tile shows at each size. An app gives its short state (2×1), its newest item (4×1) and a list or a
// player (4×2, 4×3); one that gives only the state stops at 2×1. This is the shape Companion's own providers would have.
"use strict";
const SIZES = [[1, 1], [2, 1], [4, 1], [4, 2], [4, 3]];
const Play = { music: { on: true, at: 0, sec: 72 }, podcasts: { on: false, at: 0, sec: 0 } };

const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const cover = n => `<span class="cover art${n}"></span>`;
const btn = (act, ic, label, cls = "") => `<button class="ctl ${cls}" data-act="${act}" aria-label="${label}">${Desk.icon(ic)}</button>`;
const playBtn = id => btn("toggle", Play[id].on ? "pause" : "play", Play[id].on ? "Pause" : "Play", "main");
const row = (lead, title, sub, end = "") => `<div class="row">${lead}<div class="words"><b>${title}</b>${sub ? `<span>${sub}</span>` : ""}</div>`
  + `${end ? `<em>${end}</em>` : ""}</div>`;
const dot = c => `<i class="bar" style="background:${c}"></i>`;

const now = id => DATA[id][Play[id].at % DATA[id].length];
const next = (id, n) => Array.from({ length: n }, (_, i) => DATA[id][(Play[id].at + 1 + i) % DATA[id].length]);
const length = id => id === "music" ? now(id).length : now(id).left * 60;
const playhead = id => `<div class="head-line"><span class="t-now">${clock(Play[id].sec)}</span>`
  + `<span class="track"><i style="width:${100 * Play[id].sec / length(id)}%"></i></span><span>${clock(length(id))}</span></div>`;

// rows(big): the list's rows, big when the tile is 4×3: more of them, and more on each
const listApp = (id, icon, name, state, chip, first, rows) => ({ id, icon, name, state, chip, first, rows, max: 4 });
const APPS = [
  { id: "music", icon: "music", name: "Music", max: 4,
    state: () => now("music").title,
    line: () => ({ lead: cover(now("music").art), title: now("music").title, sub: now("music").artist,
                   end: btn("back", "skip-back", "Previous") + playBtn("music") + btn("next", "skip-forward", "Next") }),
    player: () => ({ ...now("music"), sub: `${now("music").artist} · ${now("music").album}`,
                     buttons: btn("back", "skip-back", "Previous") + playBtn("music") + btn("next", "skip-forward", "Next") }),
    more: () => ["Up next", next("music", 2).map(t => row(cover(t.art), t.title, t.artist, clock(t.length))).join("")] },
  listApp("calendar", "calendar", "Calendar", () => "9:30 Planning", () => "3 today",
    () => { const e = DATA.calendar[0]; return [`${e.time} ${e.title}`, e.where]; },
    big => {
      let day = "Today";
      return DATA.calendar.slice(0, big ? 5 : 3).map(e => {
        const head = big && e.day !== day ? `<div class="day">${day = e.day}</div>` : "";
        return head + row(`<span class="time">${e.time}</span>${dot(e.color)}`, e.title, "", e.where);
      }).join("");
    }),
  listApp("mail", "mail", "Mail", () => "<u>3</u> unread", () => "3 unread",
    () => [DATA.mail[0].subject, `${DATA.mail[0].from} · ${DATA.mail[0].time}`],
    big => DATA.mail.slice(0, big ? 4 : 3).map((m, i) => big
      ? row(`<i class="new${i < 3 ? "" : " read"}"></i>`, m.from, `${m.subject} – ${m.text}…`, m.time)
      : row(`<i class="new"></i>`, m.subject, "", m.from)).join("")),
  listApp("reader", "bookmark", "Reader", () => "<u>12</u> new", () => "12 new",
    () => [DATA.reader[0].title, `${DATA.reader[0].source} · ${DATA.reader[0].time}`],
    big => DATA.reader.slice(0, big ? 4 : 3).map(r => big
      ? row(cover(r.art), r.title, `${r.source} · ${r.time}`)
      : row("", r.title, "", r.time)).join("")),
  { id: "podcasts", icon: "podcast", name: "Podcasts", max: 4,
    state: () => "<u>3</u> new",
    line: () => ({ lead: cover(now("podcasts").art), title: now("podcasts").title, sub: `${now("podcasts").show} · ${now("podcasts").left} min`,
                   end: playBtn("podcasts") }),
    player: () => ({ ...now("podcasts"), sub: now("podcasts").show,
                     buttons: btn("less", "rotate-ccw", "Back 15 seconds") + playBtn("podcasts") + btn("more", "rotate-cw", "On 30 seconds") }),
    more: () => ["New episodes", next("podcasts", 2).map(e => row(cover(e.art), e.title, e.show, `${e.left} min`)).join("")] },
  listApp("tasks", "list-checks", "Tasks", () => "<u>3</u> today", () => "3 today",
    () => [DATA.tasks[0].title, `${DATA.tasks[0].due} · ${DATA.tasks[0].list}`],
    big => DATA.tasks.slice(0, big ? 4 : 3).map(t => row(`<i class="circle"></i>`, t.title, big ? t.list : "", t.due)).join("")),
  { id: "sessions", icon: "terminal", name: "Sessions", max: 1, state: () => "2 working" },
  { id: "inbox", icon: "inbox", name: "Inbox", max: 1, state: () => "All read" },
  listApp("notes", "note", "Notes", () => "48 notes", () => "48 notes",
    () => [DATA.notes[0].title, `Edited ${DATA.notes[0].time} · ${DATA.notes[0].folder}`],
    big => DATA.notes.slice(0, big ? 4 : 3).map(n => row("", n.title, big ? `${n.text}…` : "", n.time)).join("")),
  { id: "studio", icon: "keyboard-music", name: "Studio", max: 1, state: () => "6 songs" },
];
const APP = Object.fromEntries(APPS.map(a => [a.id, a]));

// The tile's inside at SIZES[at]
function face(id, at) {
  const a = APP[id], ic = `<span class="ic">${Desk.icon(a.icon)}</span>`;
  if (at === 0) return ic;
  if (at === 1) return `${ic}<div class="words"><b>${a.name}</b><span>${a.state()}</span></div>`;
  if (at === 2 && a.line) { const l = a.line(); return `${l.lead}<div class="words"><b>${l.title}</b><span>${l.sub}</span></div><div class="ctls">${l.end}</div>`; }
  if (at === 2) {
    const [title, sub] = a.first();
    return `${ic}<div class="words"><small>${a.name}<em>${a.chip()}</em></small><b>${title}</b><span>${sub}</span></div>`;
  }
  if (a.player) {
    const p = a.player(), [title, rows] = a.more();
    return `<div class="player">${cover(p.art)}<div class="side-words"><small>${a.name}</small><b>${p.title}</b><span>${p.sub}</span>`
      + `<div class="ctls">${p.buttons}</div></div></div>${playhead(id)}`
      + (at === 4 ? `<div class="rows"><div class="day">${title}</div>${rows}</div>` : "");
  }
  return `<div class="cap">${Desk.icon(a.icon)}<b>${a.name}</b><em>${a.chip()}</em></div><div class="rows">${a.rows(at === 4)}</div>`;
}
