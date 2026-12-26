// The user's own steps ticked on a task's page (#6032), kept over the reads that don't have the tick yet. The computer
// ticks one (POST /api/tasks/step), but the iOS app answers GET /api/tasks from its own copy, which gets the change
// through the Hub some seconds later: until then each look at the copy would take the tick back on the page.

const KEEP_MS = 120000;       // a copy that still differs after this is right: ticked back elsewhere, or no Hub to bring it
const kept = new Map();       // uid → [{ key, on, saved }]; saved: when the computer had it, 0 on its way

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

// A step ticked here (on) or opened again: the entry, for saved() and forget()
export function keep(uid, key, on) {
  drop(uid, e => same(e.key, key));
  const entry = { key, on, saved: 0 };
  kept.set(uid, [...(kept.get(uid) || []), entry]);
  return entry;
}
export const forget = (uid, entry) => drop(uid, e => e === entry);

// The tasks with what was ticked here over them. read: { source, started } of a look (GET /api/tasks), which lets go of
// what it has too, and of what the computer itself no longer says; without it (an answer to a change) all is kept
export function lay(tasks, read = null) {
  if (!kept.size) return;
  for (const t of tasks) {
    for (const e of kept.get(t.uid) || []) {
      const s = find(t.steps || [], e.key);
      const known = read && e.saved && (!s || !!s.done === e.on || Date.now() - e.saved > KEEP_MS ||
                                        (read.source === "computer" && read.started >= e.saved));
      if (known) forget(t.uid, e);
      else if (s && !!s.done !== e.on) s.done = e.on ? stamp() : "";
    }
  }
}

// Whether one has been kept too long: the next look reads the tasks whole, as "same" would leave it standing
export const stale = () => [...kept.values()].flat().some(e => e.saved && Date.now() - e.saved > KEEP_MS);
