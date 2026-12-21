import QtQuick
import "kit/ClaudePasted.js" as Pasted

// The demo's Pop in Ask Claude's conversation (#5487), AskClaudeThread's state for it: a turn sent from here is
// expected from its start (session.starting) until it is done, and its parts animate as they come; a turn read back
// (the history, a restart) doesn't. Until its request's entry comes, the request is provisional (asked, askedFiles),
// shown by the thread's last turn's top, which rises in (rise) once the words have faded up out of the field. bornAt
// gives each entry when it came in view, so its delegate plays its coming in from there, and the revealer brings the
// answer's lines one by one (AskClaudeRevealer, revealAt: which entry).
Item {
    id: t
    required property Item thread         // AskClaudeThread: its session and font
    readonly property var session: thread.session
    signal rise()

    // A turn sent from here: from its start (session.starting) until it is done. Its parts animate as they come;
    // a turn read back (the history, a restart) doesn't
    property bool expecting: false
    property int youBefore: 0            // requests in entries when it was sent: one more, and it is there
    property int playedTo: -1            // entries already in view: their delegates come anew as entries change
    property string asked: ""
    property var askedFiles: []
    readonly property int youCount: session.entries.filter(e => e.kind === "you").length
    // The request on its way, shown until its entry comes, by the same AskClaudeTurnTop (lastTop) so its motion goes on
    readonly property bool provisional: expecting && asked !== "" && youCount <= youBefore
    // Nothing to show yet (a request on its way, before it rises in): the card waits at no height
    readonly property bool empty: session.entries.length === 0 && !provisional && session.live === "" && !session.pendingCard
    readonly property int riseDelay: 130   // the demo's: the words fade up out of the field first (AskClaudeFieldBox.ghost)
    Timer {
        id: riseLater
        interval: t.riseDelay
        onTriggered: {
            if (!t.session.busy) return          // it didn't start, or a new chat came meanwhile
            t.expecting = true
            t.born = ({})
            t.playedTo = t.session.entries.length - 1
            t.rise()
        }
    }
    Connections {
        target: t.session
        // After the words have faded up out of the field (AskClaudeFieldBox.ghost), as the demo's turn waits for them
        function onStartingChanged() {
            if (!t.session.starting || t.expecting || riseLater.running) return
            t.youBefore = t.youCount
            t.asked = t.session.pending
            t.askedFiles = (t.session.pendingFiles || []).map(f => ({ path: f.path, name: f.name || f.path.replace(/^.*\//, ""), image: Pasted.isPicture(f) }))
            riseLater.restart()
        }
        // Done, or never started (busy goes before starting does, review): a later request is a turn of its own
        function onBusyChanged() { if (!t.session.busy) { t.expecting = false; riseLater.stop() } }
        function onEntriesChanged() {
            if (t.session.entries.length <= t.revealAt) { t.revealAt = -1; revealer.finish() }
            if (t.session.entries.length - 1 < t.playedTo) t.playedTo = t.session.entries.length - 1
        }
        // A new block of the answer: its lines come one by one, the live text and then the entry it becomes
        function onLiveChanged() {
            if (t.session.live === "" || !t.expecting || t.revealAt === t.session.entries.length) return
            t.revealAt = t.session.entries.length
            revealer.begin()
        }
    }
    // When an entry came in view while you watched (ms), 0 for one that was there: its delegate plays its coming in
    // from there. They are all made anew as entries change, often within a step's slide (its input, its result), so
    // a new one goes on where the last left off (review)
    property var born: ({})
    function bornAt(index) {
        if (expecting && index > playedTo) {
            playedTo = index
            born[index] = Date.now()
        }
        return born[index] || 0
    }
    property int revealAt: -1             // the entry the revealed answer is (or will be, once its block ends)
    readonly property alias revealer: revealer
    AskClaudeRevealer {
        id: revealer
        readonly property var entry: t.revealAt >= 0 && t.revealAt < t.session.entries.length ? t.session.entries[t.revealAt] : null
        // The live text untrimmed: a line ends with its newline, and only then comes in (AskClaudeReveal.count)
        source: t.session.live !== "" ? t.session.live.replace(/^\s+/, "") : entry && entry.kind === "text" ? entry.text || "" : ""
        streaming: t.session.live !== ""
        size: t.thread.fontSize - 1
    }
}
