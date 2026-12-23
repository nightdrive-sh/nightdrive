import QtQuick
import "Status.js" as Status

// What an open task's page reads, for both windows that show one (#5776): the main window's and a task's own
// (TaskWindow). Its session's conversation goes in the window's lines, and a reply shown in front is marked read.
Item {
    id: reads
    required property var app           // the window: openTask, openId, lines, readingId, states, load()
    required property var cli
    required property var threads       // ThreadCache, the main window's
    required property var talk          // TaskTalk: its outbox learns what came
    required property var runs          // TaskRuns
    property bool front: false          // the window has the keys
    property bool ended: false          // a task's own window closed: it reads nothing more

    // Another task's page (the window's onOpenIdChanged): its conversation as last read (#3956), read again behind it
    function opened() {
        const kept = threads.get(app.openId)
        app.lines = kept || []
        // A page whose thread isn't in the cache shows a turning mark until its first read comes (#4911), not "The
        // session has said nothing yet." over a thread not read yet
        app.readingId = kept ? "" : app.openId
        runs.trial = []
        Qt.callLater(readThread)
        Qt.callLater(runs.readTrial)
        Qt.callLater(runs.readAccount)
    }

    // The conversation is read apart from the rest: a page opened from the sessions bar shouldn't wait behind a read of
    // every list (~0.4 s) or a change on its way (#3956)
    Cli { id: threadCli }
    function readThread() {
        const t = app.openTask
        if (!t || !t.session) { app.readingId = ""; return }
        // Only something new replaces it: a new model would put a conversation scrolled back at its end again
        threadCli.run(["thread", "--json", t.id], d => {
            if (d) { talk.outbox.seen(t.id, d.thread); threads.keep(t.id, d.thread) }
            if (app.readingId === t.id) app.readingId = ""      // read, or failed: the pane says what it has
            if (d && app.openTask && app.openTask.id === t.id && JSON.stringify(d.thread) !== JSON.stringify(app.lines)) app.lines = d.thread
        })
    }
    // While its session works or asks (Status.threadLive, #4769), and once more as it stops
    readonly property var st: app.openTask ? app.states[app.openTask.id] : null
    readonly property bool live: Status.threadLive(st)
    onLiveChanged: if (!live && !ended) Qt.callLater(readThread)
    // A terminal's turn may start and end between two reads of the sessions, never working here: its new last line
    // or end read it all the same
    readonly property string turn: Status.turnMark(st)
    onTurnChanged: if (!ended) Qt.callLater(readThread)
    Timer { interval: 3000; repeat: true; running: reads.app.visible && !reads.ended && reads.live; onTriggered: reads.readThread() }

    // A reply read (#3920): its page open, with the window in front, marks it (cli.py seen, seen.py), so it leaves
    // Needs you until the next turn. A reply that comes while the page is open and in front is read too
    readonly property bool unread: app.openTask !== null && front && Status.unread(app.openTask, st || {})
    onUnreadChanged: if (unread) Qt.callLater(markSeen)
    property string marking: ""
    function markSeen() {
        const t = app.openTask
        if (!unread || marking === t.id) return
        marking = t.id
        // --last=: a line that starts with a dash isn't an option
        cli.run(["seen", "--json", "--last=" + ((app.states[t.id] || {}).last || ""), t.id], d => { marking = ""; if (d) app.load() })
    }
}
