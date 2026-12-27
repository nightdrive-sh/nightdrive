// What a conversation shows while one reads back in it (#6136), for a session's view (detail.js) and a task's or a project
// manager's (taskthread.js): the lines there stay until its end is read again.
// - The computer gives the newest lines of a long one (transcript.py RECENT): each that came took the oldest away, and all
//   that was read moved up by its height. The ones dropped off the start are kept.
// - A turn is folded up to its newest text (steps.js), so a text went from under the eyes as the next one came. Those that
//   showed stay as they are.

const same = (a, b) => a.role === b.role && a.kind === b.kind && a.text === b.text;
const SURE = 0.8;        // of the lines in both, this many in a row the same: the ends differ while words are on their way

// log with the lines of was before it that it no longer has; log alone when they have nothing in common
export function joined(was, log) {
  if (!log.length) return log;
  for (let k = 0; k < was.length; k++) {
    const both = Math.min(was.length - k, log.length);
    let n = 0;
    while (n < both && same(was[k + n], log[n])) n++;
    if (n && n >= both * SURE) return k ? was.slice(0, k).concat(log) : log;
  }
  return log;
}

export function keptLines() {
  let lines = [], shown = new Set();
  return {
    // What to draw of log: { log, held }, held for logHTML, which fills it with the texts that show
    of(log, reading) {
      lines = reading ? joined(lines, log) : log;
      if (!reading) shown = new Set();
      return { log: lines, held: shown };
    },
    // Where it is read, over a page opened from it and back (detail.js openRef, taskthread.js place)
    now: () => ({ lines, shown: [...shown] }),
    put(was) { lines = was?.lines || []; shown = new Set(was?.shown); },
  };
}
