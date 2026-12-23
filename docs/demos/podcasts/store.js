// What the Hub keeps, the same for the window and the phone: the subscriptions, Up Next, how far each episode is, what
// plays and where. Below it, what only the phone has: its downloads and its network. Every change calls `changed`, and
// each second of playing `ticked`, so the two devices in the demo stay in step as the real ones would.
"use strict";
const Store = (() => {
  const S = { queue: ["fog-0", "engines-0", "orbit-0"], place: { "save-0": 1124, "orbit-0": 1510 }, played: new Set(["save-1", "save-2", "engines-1", "bread-1", "kernel-0", "kernel-1", "fog-1", "fog-2", "fog-3"]),
              playing: "save-0", on: "computer", running: false,
              files: { "fog-0": 1, "engines-0": .62, "save-0": 1 }, net: true, policy: "queue" };
  let undo = null;
  const heard = [], ticks = [];
  const changed = () => { fetchQueue(); heard.forEach(f => f()); };

  const left = e => e.secs - (S.place[e.id] || 0);
  const news = () => EPS.filter(e => e.pod.sub && !S.played.has(e.id) && NOW - e.date < 14 * DAY);
  const can = (e, device) => device !== "phone" || S.net || S.files[e.id] === 1;

  // Playing another one keeps the first: half heard, it goes first in Up Next. A preview of a podcast not subscribed doesn't
  function play(e, device) {
    if (!can(e, device)) return false;
    const was = EP[S.playing];
    if (was && was !== e && S.place[was.id] > 0 && was.pod.sub && !S.played.has(was.id)) S.queue.unshift(was.id);
    S.queue = S.queue.filter((id, i, a) => id !== e.id && a.indexOf(id) === i);
    S.played.delete(e.id); Object.assign(S, { playing: e.id, on: device, running: true }); changed(); return true;
  }
  function toggle(device) {
    const e = EP[S.playing]; if (!e) return true;
    if (S.running && S.on === device) S.running = false;
    else { if (!can(e, device)) return false; S.on = device; S.running = true; }
    changed(); return true;
  }
  function seek(secs) { const e = EP[S.playing]; if (!e) return; S.place[e.id] = Math.max(0, Math.min(e.secs - 1, secs)); ticks.forEach(f => f()); }
  function finish() {
    const e = EP[S.playing]; S.played.add(e.id); delete S.place[e.id];
    const next = S.queue.find(id => can(EP[id], S.on)); S.playing = next || null; S.running = !!next;
    S.queue = S.queue.filter(id => id !== next); changed();
  }

  // One step back for what a click can lose
  function keep() { const { queue, played, place, playing, running, files } = S, subs = PODS.map(p => p.sub); undo = { queue: queue.slice(), played: new Set(played), place: { ...place }, playing, running, files: { ...files }, subs }; }
  function takeBack() { if (!undo) return; const { subs, ...s } = undo; Object.assign(S, s); PODS.forEach((p, i) => { p.sub = subs[i]; }); undo = null; changed(); }
  const enqueue = (id, first) => { keep(); S.queue = S.queue.filter(x => x !== id); first ? S.queue.unshift(id) : S.queue.push(id); changed(); };
  const unqueue = id => { keep(); S.queue = S.queue.filter(x => x !== id); changed(); };
  const order = ids => { S.queue = ids; changed(); };
  function mark(id) {
    keep();
    if (S.played.has(id)) S.played.delete(id);
    else { S.played.add(id); delete S.place[id]; S.queue = S.queue.filter(x => x !== id); if (S.playing === id) Object.assign(S, { playing: null, running: false }); }
    changed();
  }
  const subscribe = p => { keep(); p.sub = !p.sub; changed(); };

  // --- The phone's files: a number up to 1 is how much has come ---
  function fetchQueue() { if (S.policy === "queue") S.queue.concat(S.playing || []).forEach(id => { if (S.files[id] == null) S.files[id] = 0; }); }
  const download = id => { if (S.files[id] == null) S.files[id] = 0; else delete S.files[id]; heard.forEach(f => f()); };
  let frozen = false;                                       // ?still: nothing moves, for pictures
  setInterval(() => {
    if (frozen || !S.net) return;
    const id = Object.keys(S.files).find(k => S.files[k] < 1); if (!id) return;
    S.files[id] = Math.min(1, S.files[id] + 9 / EP[id].secs * 6);
    S.files[id] === 1 ? heard.forEach(f => f()) : ticks.forEach(f => f());
  }, 250);
  setInterval(() => {
    if (frozen || !S.running || !S.playing) return;
    const e = EP[S.playing]; S.place[e.id] = (S.place[e.id] || 0) + 1;
    S.place[e.id] >= e.secs ? finish() : ticks.forEach(f => f());
  }, 1000);

  return { S, left, news, can, play, toggle, seek, finish, enqueue, unqueue, order, mark, subscribe, download, takeBack, changed,
           freeze: () => { frozen = true; }, onChange: f => heard.push(f), onTick: f => ticks.push(f) };
})();
