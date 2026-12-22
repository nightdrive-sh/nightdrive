// The player in its three sizes: the bar along the foot (short on a phone), the pane beside the page (a choice, for a wide
// window) and Now playing, a page over the window or a sheet over the phone. The buttons are the same in each.
"use strict";
const BACK = 15, ON = 30;
const Player = {
  skip: (secs, size) => `<button class="skip" data-act="${secs < 0 ? "back15" : "on30"}" title="${secs < 0 ? "Back 15 s  ←" : "On 30 s  →"}">${icon(secs < 0 ? "rotate-ccw" : "rotate-cw", size)}<b style="font-size:${Math.round(size * .31)}px">${Math.abs(secs)}</b></button>`,
  buttons(d, size) {
    const here = S.running && S.on === d.id;
    return `<div class="ctl">${Player.skip(-BACK, size)}<button class="main" data-act="toggle" title="Play, pause  Space">${icon(here ? "pause" : "play", Math.round(size * .85))}</button>${Player.skip(ON, size)}</div>`;
  },
  seek(e) { const at = S.place[e.id] || 0; return `<div class="seek"><span data-at="${e.id}">${clock(at)}</span><div class="track" data-seek><i data-line="${e.id}" style="width:${at / e.secs * 100}%"></i></div><span data-to="${e.id}">−${clock(e.secs - at)}</span></div>`; },
  // It plays on the other device: play here takes it over, from the same place
  where: d => S.running && S.on !== d.id ? `<span class="where">${icon(d.phone ? "monitor" : "smartphone", 13)}On the ${S.on}</span>` : "",
  bar(d) {
    const e = EP[S.playing]; if (!e) return "";
    const at = (S.place[e.id] || 0) / e.secs * 100, name = `${Covers.img(e.pod)}<div class="t"><b>${esc(e.title)}</b><span>${Player.where(d) || esc(e.pod.name)}</span></div>`;
    if (d.phoneSize) return `<div class="mini" data-act="open">${name}<button class="main" data-act="toggle">${icon(S.running && S.on === d.id ? "pause" : "play", 20)}</button>${Player.skip(ON, 26)}<em class="line"><i data-line="${e.id}" style="width:${at}%"></i></em></div>`;
    return `<div class="who" data-act="open" title="Now playing  N">${name}</div><div class="mid">${Player.buttons(d, 22)}${Player.seek(e)}</div><div class="end">${hb("queuepage", "list-music", "Up Next  2")}</div>`;
  },
  next(d, n) { const es = S.queue.slice(0, n).map(id => EP[id]); return es.length ? `<h3>Up Next</h3>${es.map(e => Parts.row(e, d)).join("")}` : ""; },
  pane(d) {
    const e = EP[S.playing]; if (!e) return empty("headphones", "Nothing playing", "Pick an episode");
    return `<div class="big" data-act="open">${Covers.img(e.pod)}</div><b class="nt">${esc(e.title)}</b><span class="np link" data-act="podcast" data-pod="${e.pod.id}">${esc(e.pod.name)}</span>${Player.where(d)}${Player.seek(e)}${Player.buttons(d, 26)}<div class="nx">${Player.next(d, 5)}</div>`;
  },
  now(d) {
    const e = EP[S.playing]; if (!e) return "";
    return `<div class="nowhead">${hb("close", "chevron-down", "Close  Esc", "", 22)}<span>${Player.where(d) || "Now playing"}</span>${hb("more", "ellipsis", "More", `data-ep="${e.id}"`, 20)}</div>
      <div class="nowbody"><div class="big">${Covers.img(e.pod)}</div><div class="side2"><b class="nt">${esc(e.title)}</b><span class="np link" data-act="podcast" data-pod="${e.pod.id}">${esc(e.pod.name)}</span>
      ${Player.seek(e)}${Player.buttons(d, 38)}<p class="notes">${esc(e.about)}</p><div class="nx">${Player.next(d, d.phoneSize ? 1 : 3)}</div></div></div>`;
  },
};
