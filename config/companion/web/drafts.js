// Text written and not yet saved, kept on this device (localStorage) so a reload, or iOS ending the page in the
// background, doesn't take it (#4778). One entry each, under its kind and key: a note's (notedraft.js), a task's note
// (tasksheet.js).
const KEEP = "nightdrive.draft.";
const here = new Map();     // what localStorage didn't take (private mode, full): this page alone has it

export function keep(kind, key, value) {
  const k = `${KEEP}${kind}.${key}`, v = JSON.stringify(value);
  try { localStorage.setItem(k, v); here.delete(k); } catch { here.set(k, v); }
}

export function kept(kind, key) {
  const k = `${KEEP}${kind}.${key}`;
  try { return JSON.parse(here.get(k) || localStorage.getItem(k) || "null"); } catch { return null; }
}

export function drop(kind, key) {
  here.delete(`${KEEP}${kind}.${key}`);
  try { localStorage.removeItem(`${KEEP}${kind}.${key}`); } catch { /* none kept */ }
}

// [[key, value]] of a kind
export function all(kind) {
  const start = `${KEEP}${kind}.`;
  let keys = [];
  try { keys = Object.keys(localStorage); } catch { /* none kept */ }
  return [...new Set([...keys, ...here.keys()])].filter(k => k.startsWith(start)).map(k => k.slice(start.length))
    .map(k => [k, kept(kind, k)]).filter(([, v]) => v);
}
