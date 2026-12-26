// The user's own steps ticked on a task's page (#6032), kept over the reads that don't have the tick yet. The computer
// ticks one (POST /api/tasks/step), but the iOS app answers GET /api/tasks from its own copy, which gets the change
// through the Hub some seconds later: until then each look at the copy would take the tick back on the page.

const KEEP_MS = 120000;       // a copy that still differs after this is right: ticked back elsewhere, or no Hub to bring it
const kept = new Map();       // uid → [{ key, on, was, saved }]; was: what to go back to when it is
                              // refused; saved: when the computer had it, 0 on its way

// What names a step: its id, else (one from before ids, or the app's copy, which leaves ids out) its place and words.
// All of it goes with the request, so the computer finds the step though one before it was removed
export const keyOf = (s, at) => ({ ...(s.id ? { id: s.id } : {}), text: s.text, cmd: s.cmd || "", at });
const words = (s, k) => s.text === k.text && (s.cmd || "") === k.cmd;
const same = (a, b) => a.id && b.id ? a.id === b.id : a.at === b.at && words(a, b);
export function find(steps, k) {
  return (k.id && steps.find(s => s.id === k.id)) || (steps[k.at] && words(steps[k.at], k) ? steps[k.at] : steps.find(s => words(s, k)));
}

const stamp = () => new Date().toISOString().replace(/[-:]|\.\d+/g, "");
const drop = (uid, gone) => {
  const left = (kept.get(uid) || []).filter(e => !gone(e));
  if (left.length) kept.set(uid, left); else kept.delete(uid);
};

// A step ticked here (on) or opened again, shown as `was` until now: the entry, for saved() and forget(). One tapped again
// before the first is answered goes back to what was before both: the first's tick may be refused too
export function keep(uid, key, on, was) {
  const first = (kept.get(uid) || []).find(e => same(e.key, key) && !e.saved);
  drop(uid, e => same(e.key, key));
  const entry = { key, on, was: first ? first.was : was, saved: 0 };
  kept.set(uid, [...(kept.get(uid) || []), entry]);
  return entry;
}
// The computer has it: a later tap on the same step, still on its way, goes back to this
export function saved(uid, entry) {
  entry.saved = Date.now();
  for (const e of kept.get(uid) || []) if (e !== entry && same(e.key, entry.key)) e.was = entry.on ? stamp() : "";
}
export const forget = (uid, entry) => drop(uid, e => e === entry);

// The tasks with what was ticked here over them. read: { source, started } of a look (GET /api/tasks), which lets go of
// what it has too, and of what the computer itself no longer says; without it (an answer to a change) all is kept
export function lay(tasks, read = null) {
  if (!kept.size) return;
  for (const t of tasks) {
    for (const e of kept.get(t.uid) || []) {
      const s = find(t.steps || [], e.key);
      const known = read && e.saved && (!s || !!s.done === e.on ||
                                        (read.source === "computer" && read.started >= e.saved));
      if (known) forget(t.uid, e);
      else if (s && !!s.done !== e.on) s.done = e.on ? stamp() : "";
    }
  }
}

// Lets go of those kept too long, whether or not their task is in the answers (one done long ago isn't): true when there
// were any, and the next look reads the tasks whole, as "same" would leave the tick standing
export function expired() {
  const old = e => e.saved && Date.now() - e.saved > KEEP_MS;
  const uids = [...kept.keys()].filter(uid => kept.get(uid).some(old));
  for (const uid of uids) drop(uid, old);
  return uids.length > 0;
}
