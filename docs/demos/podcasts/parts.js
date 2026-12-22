// The pieces both widths draw from: an episode's row, its actions, a podcast's card, times. What differs by width is
// the CSS's; what differs by device (a phone's finger, its downloads) comes in as `d`, the Device (device.js).
"use strict";
const icon = Desk.icon, S = Store.S;
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const clock = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, p = n => String(n).padStart(2, "0"); return (h ? h + ":" + p(m) : m) + ":" + p(s % 60); };
const mins = s => { const m = Math.max(1, Math.round(s / 60)); return m < 60 ? m + " min" : `${Math.floor(m / 60)} h ${m % 60 ? m % 60 + " min" : ""}`.trim(); };
const dayOf = e => { const n = Math.floor((new Date(NOW).setHours(24, 0, 0, 0) - e.date) / DAY); return n < 1 ? "Today" : n < 2 ? "Yesterday" : n < 7 ? e.date.toLocaleDateString("en", { weekday: "long" }) : `${e.date.getDate()} ${e.date.toLocaleDateString("en", { month: "long" })}`; };
const count = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const hb = (act, i, tip, more = "", size = 18) => `<button class="hb" data-act="${act}" title="${tip}" ${more}>${icon(i, size)}</button>`;

const Parts = {
  // How far it is, or that it was heard; the ring and the words follow the player each second (Device.tick)
  time(e) { const at = S.place[e.id]; return S.played.has(e.id) ? "Played" : at ? `<span data-left="${e.id}">${mins(e.secs - at)} left</span>` : mins(e.secs); },
  ring: (id, part) => `<svg class="ring" viewBox="0 0 20 20" ${id ? `data-ring="${id}"` : ""}><circle cx="10" cy="10" r="8"/><circle class="v" cx="10" cy="10" r="8" pathLength="100" stroke-dasharray="${part * 100} 100"/></svg>`,
  // The phone's file of an episode: nothing, waiting, coming, here
  file(e, d) {
    if (!d.phone) return ""; const f = S.files[e.id];
    if (f == null) return ""; if (f === 1) return `<i class="file here" title="On the phone">${icon("arrow-down-to-line", 12)}</i>`;
    return `<i class="file" title="${f ? "Downloading" : "Waits for its turn"}">${f ? Parts.ring(e.id, f) : icon("arrow-down-to-line", 12)}</i>`;
  },
  playBtn(e, d, cls = "") {
    const on = S.playing === e.id && S.running && S.on === d.id;
    return `<button class="pb ${cls}${on ? " on" : ""}" data-act="play" data-ep="${e.id}" title="${on ? "Pause" : "Play"}">${icon(on ? "pause" : "play", 15)}</button>`;
  },
  row(e, d, { grip, podcast = true, day } = {}) {
    const at = S.place[e.id], queued = S.queue.includes(e.id), off = !Store.can(e, d.id);
    // Narrow, the time goes first: the podcast's name is what may be cut
    const parts = [podcast ? esc(e.pod.name) : "", day ? dayOf(e) : "", Parts.time(e)].filter(Boolean), line = (d.phoneSize && podcast ? parts.reverse() : parts).join(" · ");
    return `<div class="ep${S.playing === e.id ? " now" : ""}${S.played.has(e.id) ? " heard" : ""}${off ? " off" : ""}${d.cur === e.id ? " cur" : ""}" data-act="episode" data-ep="${e.id}">
      ${grip ? `<span class="grip" title="Drag to move">${icon("grip-vertical", 16)}</span>` : ""}${podcast ? Covers.img(e.pod) : ""}
      <div class="t"><b>${esc(e.title)}</b><span>${Parts.file(e, d)}${line}</span>${at ? `<em class="line"><i data-line="${e.id}" style="width:${at / e.secs * 100}%"></i></em>` : ""}</div>
      <div class="acts">${grip ? hb("unqueue", "x", "Remove from Up Next  D", `data-ep="${e.id}"`, 16) : hb(queued ? "unqueue" : "enqueue", queued ? "check" : "list-plus", queued ? "In Up Next  Q" : "Add to Up Next  Q", `data-ep="${e.id}"`, 17)}${hb("more", "ellipsis", "More  M", `data-ep="${e.id}"`, 17)}</div>
      ${Parts.playBtn(e, d)}</div>`;
  },
  // New episodes as cards: the cover large, what the episode is about
  card(e, d) {
    return `<div class="card ep${S.playing === e.id ? " now" : ""}${Store.can(e, d.id) ? "" : " off"}${d.cur === e.id ? " cur" : ""}" data-act="episode" data-ep="${e.id}">${Covers.img(e.pod)}
      <div class="t"><span>${esc(e.pod.name)} · ${dayOf(e)}</span><b>${esc(e.title)}</b><p>${esc(e.about)}</p>
      <div class="foot">${Parts.playBtn(e, d)}<span>${Parts.file(e, d)}${Parts.time(e)}</span>${hb(S.queue.includes(e.id) ? "unqueue" : "enqueue", S.queue.includes(e.id) ? "check" : "list-plus", "Up Next  Q", `data-ep="${e.id}"`, 17)}${hb("more", "ellipsis", "More  M", `data-ep="${e.id}"`, 17)}</div></div></div>`;
  },
  subBtn: (p, cls = "") => `<button class="btn ${cls} ${p.sub ? "" : "strong"}" data-act="subscribe" data-pod="${p.id}">${icon(p.sub ? "check" : "plus", 15)}${p.sub ? "Subscribed" : "Subscribe"}</button>`,
  // A podcast found: a row to its page
  found: p => `<div class="found" data-act="podcast" data-pod="${p.id}">${Covers.img(p)}<div class="t"><b>${esc(p.name)}</b><span>${esc(p.by)} · ${p.cat}</span></div>${Parts.subBtn(p)}</div>`,
  // Claude's suggestion: why this one, what it is, its newest episode to hear before subscribing
  suggestion(p, why, d) {
    const e = p.episodes[0], on = S.playing === e.id;
    return `<div class="sug"><div class="top" data-act="podcast" data-pod="${p.id}">${Covers.img(p)}<div class="t"><b>${esc(p.name)}</b><span>${esc(p.by)} · ${p.cat} · ${mins(p.len * 60)}</span><p>${esc(p.about)}</p></div></div>
      <p class="why">${icon("sparkles", 14)}<span>${esc(why)}</span></p>
      <div class="try${on ? " now" : ""}">${Parts.playBtn(e, d)}<div class="t"><span>Newest · ${dayOf(e)}</span><b>${esc(e.title)}</b></div><small data-left="${e.id}">${Parts.time(e)}</small></div>
      <div class="foot">${Parts.subBtn(p)}<button class="btn quiet" data-act="podcast" data-pod="${p.id}">All episodes</button></div></div>`;
  },
};
