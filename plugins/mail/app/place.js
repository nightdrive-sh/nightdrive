.pragma library

// Where the thread list stands when it has been read again (#4714), as plain logic for listplace_test.py; Reading.qml does
// what it says. The keys act on the thread the list stands on, so a wrong answer here is a wrong thread in Trash.

// The list now instead of was, the same folder read again (a sync, a move): { index, found, picked }. The thread the
// keyboard was on keeps it (found), wherever it is now. When it has gone, the one that was after it has it, or else
// before it: never simply the first, which the user may not have looked at. Picked threads stay picked while they are
// there, a single one too.
function settle(was, current, picked, now) {
    const at = {}
    now.forEach((t, i) => at[t.thread] = i)
    const left = picked.filter(id => at[id] !== undefined)
    const of = i => was[i] ? at[was[i].thread] : undefined
    if (of(current) !== undefined) return { index: of(current), found: true, picked: left }
    for (let i = current + 1; i < was.length; i++)
        if (of(i) !== undefined) return { index: of(i), found: false, picked: left }
    for (let i = current - 1; i >= 0; i--)
        if (of(i) !== undefined) return { index: of(i), found: false, picked: left }
    return { index: now.length ? Math.min(Math.max(0, current), now.length - 1) : -1, found: false, picked: left }
}

// What a list being read is for. Only the newest read's answer counts, so one asked for meanwhile must not lose what an
// earlier one was to do: the timer's read of the same folder (KEEP) after a notification's "open this message" (TURN)
// opens the message. Another folder, search or message asked for later is what the user wants now.
var KEEP = 0        // the same list, staying where it is
var REJOIN = 1      // the same list, looking for a thread whose id has changed
var TURN = 2        // another list: a folder, a search, a message to open
function merge(waiting, next) { return waiting && waiting.kind > next.kind ? waiting : next }

// The list without the threads on their way out of it (hidden: [{ thread, query }]): a read that started before the
// move has ended would bring them back for a moment. Only in the list they left: they show in the folder they go to.
function without(list, hidden, query) {
    return list.filter(t => !hidden.some(h => h.thread === t.thread && h.query === query))
}
