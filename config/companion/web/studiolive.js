// The song open in Studio, as the control surface has it (#5727, protocol.md › Studio's control surface): the event
// stream that tells it in parts, and the fingers' changes on their way there.
//
// A drag is many changes and the network slower than a finger, so one POST is on its way at a time and each control's
// newest value waits for the next. What is under a finger shows as the finger left it, not as the stream tells it a
// moment late: a value set here is kept over the song's (`mine`) until the song says the same.
//
// Everything set while any finger is down is one step of Undo: `held` in a POST, and an `end` in the queue where the
// last finger lifted, so the next drag, however soon, is a step of its own.
import { toast } from "./api.js";

const PATH = "/api/studio/live";
const PACE_MS = 30;         // between two POSTs of a drag: Studio takes its MIDI keyboard's knobs at the same pace
const AGAIN_MS = 1000;      // held is said again this often: Studio ends the step after 3 s of silence
const TRUST_MS = 800;       // a value sent that the song never came to say (another hand turned it) is let go after this
const ERA_MS = 400;         // an undo's new era comes in the stream, a moment before or after its answer
const FAILED_MS = 500;      // after a POST that failed, before the next
const POST_MS = 5000;
const STALE_MS = 40000;     // the server pings every 15 s
const HISTORY = ["undo", "redo"];

// status: "wait" before the first word, "open", "closed" (Studio isn't open) or "off" (no connection)
export const live = { status: "wait", era: null, parts: {}, client: null };
// The meters' peaks as last told: { levels: { track id: peak }, peak, input: the armed track's input's }
export const heard = { levels: {}, peak: 0, input: 0 };
let changed = () => {}, replaced = () => {}, warn = () => {};
let es = null, wanted = false, heardAt = 0;
let queue = [];             // { op, era } (era: the song it was made for, none for the transport's) or { end: true }
let held = 0;               // fingers down
let told = false;           // the last POST said held
let saidAt = 0, busy = false, timer = 0, notBefore = 0;
let meters = false;         // the page shows meters, so the levels are to come
let metersTold = false;     // what Studio last heard of that, on this connection to it; null when it isn't known
const mine = new Map();     // "synth 3 cutRest", "mix 3 volume", "effect 3 0 delay mix" → { v, at: when its POST was answered, 0 before }
const ON = "@on";           // an effect's switch among its knobs there

// ---- The stream

// onChange: something to draw; onReplaced: another song (or this one after an undo), so no finger may go on turning it;
// with "chain" only another track is picked or its effects changed, which the mixer's fingers needn't mind;
// onSay(text): something went wrong in Studio (a take the disk refused)
export function start(onChange, onReplaced, onSay) {
  changed = onChange;
  replaced = onReplaced;
  warn = onSay;
  wanted = true;
  Object.assign(live, { status: "wait", era: null, parts: {}, client: null });
  connect();
}
export function stop() {
  wanted = meters = false;
  es?.close();
  es = null;
  forget();
}
function forget() { queue = []; mine.clear(); told = metersTold = false; live.client = null; silent(); }
function silent() { heard.levels = {}; heard.peak = heard.input = 0; }

function connect() {
  es?.close();
  replaced();
  forget();
  live.status = "wait";     // nothing can be pressed till it is there: a press now would go nowhere
  heardAt = Date.now();
  changed();
  const s = es = new EventSource(PATH);
  const on = (name, fn) => s.addEventListener(name, e => {
    if (s !== es) return;
    heardAt = Date.now();
    fn(e.data && JSON.parse(e.data));
  });
  on("state", d => {
    // The whole anew: a new stream, or Studio closed or opened, whose eras begin at 1 again. What waited was for the song
    // before, and would land on another with the same era and track
    replaced();
    forget();
    live.client = d.client;
    live.status = d.open ? "open" : "closed";
    live.parts = d.parts;
    era(d.era);
    settle();
    changed();
    flush();        // the meters, if they show, are asked for anew
  });
  on("change", d => {
    const was = chain();
    Object.assign(live.parts, d.parts);
    // Before the next drawing: of two effects alike, only this tells that the one under a finger moved
    if (chain() !== was) replaced("chain");
    era(d.era);
    settle();
    changed();
  });
  on("levels", d => { Object.assign(heard, d); if (meters) changed(); });
  on("say", d => warn(d.text));
  on("ping", () => {});
  s.onerror = () => {
    if (s !== es) return;
    // The browser opens it again by itself, as another client: what waited was the last one's
    forget();
    live.status = "off";
    replaced();
    changed();
  };
}
const chain = () => JSON.stringify([live.parts.picked, live.parts.effects?.map(f => f.type)]);
function era(now) {
  if (now === live.era) return;
  live.era = now;
  mine.clear();
  replaced();
}

setInterval(() => {
  if (!wanted || document.visibilityState !== "visible") return;
  if (!es || es.readyState === EventSource.CLOSED || Date.now() - heardAt > STALE_MS) connect();
}, 2000);
// Open only while it shows: asleep, iOS would keep a connection in name only
document.addEventListener("visibilitychange", () => {
  if (!wanted) return;
  if (document.visibilityState === "visible") return connect();
  replaced();
  es?.close();
  es = null;
});

// ---- What is set here, over what the song says

const none = v => v ?? null;
const same = (a, b) => none(a) === none(b) || typeof a === "number" && typeof b === "number" && Math.abs(a - b) < 1e-9;

// Where a change's values go: a track's sound, or one effect of its chain (by its place and type, as Studio checks it)
const place = o => o.op === "effect" ? `effect ${o.track} ${o.index} ${o.type}` : `${o.op} ${o.track}`;

// The song's own values of a track's sound, with those set here over them. A null isn't kept: back at the preset's place
export const values = (op, track, own) => over(place({ op, track }), own);
// One effect of the picked track's chain, for what is drawn of it to hold on to: a finger that moves after another track
// was picked or the chain changed, before the page is drawn anew, turns nothing then, rather than what came in its place
export const aim = index => ({ op: "effect", track: live.parts.picked, index, type: live.parts.effects[index].type });
const there = fx => live.parts.picked === fx.track ? live.parts.effects?.find((f, i) => i === fx.index && f.type === fx.type) : undefined;
// It the same way as values: { type, on, params }
export function effect(fx) {
  const f = there(fx), { [ON]: on, ...params } = over(place(fx), { ...f?.params, [ON]: f?.on !== false });
  return { type: fx.type, on, params };
}
function over(at, own) {
  const out = { ...own }, head = at + " ";
  for (const [key, m] of mine) {
    if (!key.startsWith(head)) continue;
    const k = key.slice(head.length);
    if (m.v === null) delete out[k]; else out[k] = m.v;
  }
  return out;
}
// A track's mix the same way: { volume, pan, mute, solo, … }; undefined once it is gone
export function mix(track) {
  const t = live.parts.tracks?.find(t => t.id === track);
  return t && over(place({ op: "mix", track }), t);
}
// What the song says of one set here; undefined when it doesn't tell of it (another track is picked)
function says(key) {
  const p = live.parts, [op, track, ...rest] = key.split(" ");
  if (op === "mix") return p.tracks?.find(t => String(t.id) === track)?.[rest[0]];      // any track's, picked or not
  if (String(p.picked) !== track) return undefined;
  if (op !== "effect") return p.sound?.[op] ? none(p.sound[op][rest[0]]) : undefined;
  const [index, type, k] = rest, f = p.effects?.[index];
  return f?.type !== type ? undefined : k === ON ? f.on !== false : none(f.params?.[k]);
}
function settle() {
  const now = performance.now();
  for (const [key, m] of mine) {
    if (!m.at) continue;
    const said = says(key);
    if (now - m.at > TRUST_MS || said !== undefined && same(said, m.v)) mine.delete(key);
  }
}

// ---- The fingers

export function hold() { held++; }
export function release() {
  if (!held || --held) return;
  queue.push({ end: true });
  flush();
}
export const isHeld = () => held > 0;

// A track's sound turned: op "synth", "fm" or "sound", changes { control: value }
export const set = (op, track, changes) => turn({ op, track }, changes);
// A track's volume, pan, mute or solo; nothing on one just removed in Studio
export const setMix = (track, changes) => { if (mix(track)) turn({ op: "mix", track }, changes); };
// An effect's knobs (fx: aim's), or on and off
export const setEffect = (fx, changes) => { if (there(fx)) turn(fx, changes); };
export function switchEffect(fx, on) {
  if (live.status !== "open" || !there(fx)) return;
  const op = { ...fx, on };
  mine.set(`${place(op)} ${ON}`, { v: on, at: 0 });
  act(op);
}
export const effectPreset = (fx, preset) => { if (there(fx)) act({ ...fx, preset }); };

function turn(what, changes) {
  if (live.status !== "open") return;
  const at = place(what);
  for (const k in changes) mine.set(`${at} ${k}`, { v: changes[k], at: 0 });
  // Into the one that waits already, unless something else (a preset) came after it
  for (let i = queue.length - 1; i >= 0; i--) {
    const q = queue[i];
    if (q.end || !q.op.values || q.era !== live.era) break;
    if (place(q.op) === at) { Object.assign(q.op.values, changes); return flush(); }
  }
  queue.push({ op: { ...what, values: { ...changes } }, era: live.era });
  if (!held) queue.push({ end: true });
  flush();
}
// Anything else on a track: { op, track, … }
export function act(op) {
  if (live.status !== "open") return;
  // A whole sound is on its way: what was turned before it no longer shows over it
  if (op.op === "preset") mine.clear();
  // An effect's own knobs only: its switch and the other effects stay as they were set
  if (op.op === "effect" && op.preset !== undefined) {
    for (const key of [...mine.keys()]) if (key.startsWith(place(op) + " ") && !key.endsWith(ON)) mine.delete(key);
  }
  queue.push({ op, era: live.era });
  if (!held) queue.push({ end: true });
  flush();
}
// An audio track's input opened for a take, or closed
export const arm = (track, on) => act({ op: "arm", track, on });
// Whether the levels are to come: told to Studio with the next POST, and again on a new connection
export function showMeters(on) {
  if (meters === on) return;
  meters = on;
  if (!on) silent();
  flush();
}
export function button(name) {
  // Undone in the middle of a drag, the drag would go on over it
  if (live.status !== "open" || HISTORY.includes(name) && held) return;
  queue.push({ op: { op: "button", name }, press: true });
  flush();
}

// ---- The way there

// The next POST's changes: up to where the fingers lifted, an undo alone; null when there is nothing to say
function next() {
  const ops = [];
  let end = false;
  while (queue.length) {
    const q = queue[0], history = q.press && HISTORY.includes(q.op.name);
    if (history && ops.length) break;
    queue.shift();
    if (q.end) {
      if (!ops.length && !told) continue;
      end = true;
      break;
    }
    if (!q.press && q.era !== live.era) continue;      // made for the song before
    ops.push(q.op);
    if (history) break;
  }
  if (!ops.length && !end && meters === metersTold && !(told && held && performance.now() - saidAt >= AGAIN_MS)) return null;
  return { ops, held: !end && held > 0 };
}

function flush() {
  if (busy || !live.client || live.status !== "open") return;
  clearTimeout(timer);
  const now = performance.now();
  // A drag's steps are paced; a press, a pick and the end of a drag go at once
  const quick = queue.some(q => q.end || !q.op.values);
  const wait = Math.max(notBefore - now, quick ? 0 : saidAt + PACE_MS - now);
  if (wait > 0) { timer = setTimeout(flush, wait); return; }
  const body = next();
  if (body) send(body);
}

async function send({ ops, held: down }) {
  busy = true;
  saidAt = performance.now();
  const { client, era: made } = live, levels = meters;
  const presses = ops.filter(o => o.op === "button");
  let r = null, got = {};
  try {
    r = await fetch(PATH, {
      method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" },
      body: JSON.stringify({ client, era: made, ops, held: down, ...(levels !== metersTold && { levels }) }), signal: AbortSignal.timeout?.(POST_MS),
    });
    got = await r.json().catch(() => ({}));
  } catch { /* no answer: r stays null */ }
  if (client === live.client) {
    if (r?.ok) {
      told = down;
      metersTold = levels;
      answered(ops);
      if (presses.some(o => HISTORY.includes(o.name)) && live.era === made) await nextEra(made);
    } else {
      // What was set isn't in the song: it shows the song's own again
      told = false;
      // Studio may have taken it though its answer never came: said again, whatever the page wants by then
      if (levels !== metersTold) metersTold = null;
      mine.clear();
      if (got.stale) queue.unshift(...presses.filter(o => !HISTORY.includes(o.name)).map(op => ({ op, press: true })));
      else {
        notBefore = performance.now() + FAILED_MS;
        if (ops.length) toast(!got.gone && got.error || "No connection to the computer", true);
        if (got.gone) connect();
      }
      changed();
    }
  }
  busy = false;
  flush();
}
function answered(ops) {
  const now = performance.now();
  for (const o of ops) {
    if (o.op === "button") continue;
    const sent = o.on === undefined ? o.values : { ...o.values, [ON]: o.on };
    for (const k in sent) {
      const m = mine.get(`${place(o)} ${k}`);
      if (m && same(m.v, sent[k])) m.at = now;
    }
  }
  settle();
  // One the song never says is let go though nothing more comes
  setTimeout(() => { if (mine.size) { settle(); changed(); } }, TRUST_MS + 20);
}
function nextEra(was) {
  return new Promise(resolve => {
    const from = performance.now();
    const look = () => live.era !== was || performance.now() - from > ERA_MS ? resolve() : setTimeout(look, 10);
    look();
  });
}
// Fingers at rest: held is said again
setInterval(() => { if (told && held) flush(); }, 250);
