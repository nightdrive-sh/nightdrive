// Words sent to a session that its log doesn't have yet (#3139). The log is read every 2 s and Claude Code writes a
// prompt only once it took it, so without these your own words came seconds after you let go. Each shows at once at
// the end of the session's view, faded, until a prompt with the same words turns up in the log after where the log
// ended when they went; then the log's own line is the one shown, never both.
// They didn't get there when the request failed, or when the log still lacks them GRACE_MS after they went and the
// session was last at work: a prompt given mid-turn is written only when Claude reads it in, with its next tool
// result, so while the session works they are waiting, not lost. Not there, they stay in sight with why and Send again.
// Words the computer saw Claude Code take (how: "taken", #6090) did get there, whatever the log says: no Send again, which
// would send them twice. For the same reason each message has an id, kept by Send again after a request that failed: one
// whose answer was lost on the way is then not typed a second time (sends.py). Where the computer can't tell whether they
// went (final), Send again isn't offered: they are in the field too, for you to decide once you have looked.
import { get, subscribe, uuid } from "./api.js";

const GRACE_MS = 20000;
const ANCHOR = 3;          // the log's last lines kept as where it ended when the words went
const LATE = "It was typed, but the session doesn't have it";
const SAME = 300;          // characters compared: the log keeps a long prompt cut, the paste drops control codes

const sent = new Map();    // session id → [{ key, id, text, at, anchor, sending, failed, why, final, went, taken, late }], oldest first
const busyAt = new Map();  // session id → when it was last seen at work
const listeners = [];
let next = 0;

export function onPending(fn) { listeners.push(fn); }
function changed(id) { for (const fn of listeners) fn(id); }

// composed and without a byte order mark, as the computer sends them (control.py's clean)
const norm = s => String(s ?? "").normalize("NFC").replace(/\ufeff/g, "").replace(/[\x00-\x1f\x7f]+/g, " ").replace(/\s+/g, " ").trim().slice(0, SAME);
const same = (a, b) => a.role === b.role && a.kind === b.kind && a.text === b.text;

export function pending(id) { return sent.get(id) || []; }

// Before the words go: where the log ends now. Read before the request, so the words can't be in it yet.
async function anchorOf(id) {
  try {
    const log = await get(`/api/sessions/${encodeURIComponent(id)}/log`);
    return Array.isArray(log) ? log.slice(-ANCHOR).map(({ role, kind, text }) => ({ role, kind, text })) : null;
  } catch { return null; }
}

// Sends words with deliver(id) (a promise of the request's answer: { ok, how } or { ok: false, error }) and keeps them
// until the log has them; true when the request went.
// Sending the same words again takes the place of ones that didn't get there.
export async function track(id, text, deliver) {
  const again = p => p.failed && norm(p.text) === norm(text);
  const all = sent.get(id) || [], list = all.filter(p => !again(p));
  const p = { key: `p${++next}`, id: all.find(p => p.failed && !p.went && !p.final && p.text === text)?.id || uuid(), text, at: Date.now(),
              anchor: null, sending: true, failed: false };
  list.push(p);
  sent.set(id, list);
  changed(id);
  p.anchor = await anchorOf(id);
  const answer = await deliver(p.id);
  p.sending = false;
  p.went = !!answer.ok;
  p.taken = answer.how === "taken";
  if (!p.went) { p.failed = true; p.why = answer.error; p.final = !!answer.final; changed(id); }
  return p.went;
}

// The first place in log after the anchor (its lines in a row); 0 when it isn't there (moved out of the log's window,
// or not known): then any matching prompt counts
function after(log, anchor) {
  if (!anchor?.length) return 0;
  for (let i = 0; i + anchor.length <= log.length; i++) {
    if (anchor.every((a, j) => same(a, log[i + j]))) return i + anchor.length;
  }
  return 0;
}

// The view's log came: what it has is no longer pending, what it lacks too long didn't get there. True when changed.
export function reconcile(id, log) {
  const list = sent.get(id);
  if (!list?.length || !Array.isArray(log)) return false;
  const now = Date.now(), quiet = now - (busyAt.get(id) || 0);
  let from = 0, change = false;
  const keep = [];
  for (const p of list) {
    if (p.sending) { keep.push(p); continue; }        // its request hasn't come back: the log can't have it yet
    const start = Math.max(from, after(log, p.anchor));
    const want = norm(p.text);
    const i = log.findIndex((e, k) => k >= start && e.role === "user" && e.kind === "text" && norm(e.text) === want);
    if (i >= 0) { from = i + 1; change = true; continue; }        // the log's own line shows it now
    if (!p.failed && !p.late && now - p.at > GRACE_MS && quiet > GRACE_MS) {
      if (p.taken) p.late = true; else { p.failed = true; p.why = LATE; }
      change = true;
    }
    keep.push(p);
  }
  if (keep.length) sent.set(id, keep); else sent.delete(id);
  return change;
}

export function forget(id, key) {
  const list = (sent.get(id) || []).filter(p => p.key !== key);
  if (list.length) sent.set(id, list); else sent.delete(id);
  changed(id);
}

// While it works (or waits on a permission) words given mid-turn wait to be read in
subscribe(state => {
  for (const s of state?.sessions || []) {
    if (s.state === "working" && !s.background || s.state === "permission") busyAt.set(s.id, Date.now());
  }
});
