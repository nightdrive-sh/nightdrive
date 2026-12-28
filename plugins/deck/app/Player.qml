import QtQuick
import Quickshell

// What Deck says (DeckState.qml: the playing track, read from its state file) with the queue and the station, and the
// commands of the window that change them (`deck ctl`). Its own file so the window's views read one place for what plays.
DeckState {
    id: root
    required property var win

    deckBin: win.deckBin
    windowBin: Quickshell.shellDir + "/../bin/deck-window"      // this checkout's, also in a window tried from a worktree
    settleTime: 1500

    readonly property var queue: info && info.queue ? info.queue : []
    readonly property var radio: info && info.radio ? info.radio : null
    // Deck's latest error (a failed search, an empty station…): shown as a toast (danger) when it changes
    readonly property string deckError: info && info.error ? info.error : ""
    onDeckErrorChanged: if (deckError !== "") { win.act.showNote(deckError, true); win.act.radioStarting = "" }

    // The window is there before Deck answers (#6189): what is asked of it while it starts is held and done in order once
    // it answers; while it waits for the sign-in or doesn't run, the note says that nothing comes of it.
    property var held: []
    function ctl(args) {
        if (alive) send(args)
        else if (waits === "starting" || !known) held = held.concat([args])
        else refuse()
    }
    // Later, over the caller's own note ("Queued: …")
    function refuse() {
        held = []
        Qt.callLater(() => {
            win.act.radioStarting = ""
            win.act.showNote(waits === "signin" ? "Sign in to Spotify first" : "Deck isn't running", true)
        })
    }
    onAliveChanged: {
        if (!alive || !held.length) return
        // One shell, as in playQueued: separate processes could overtake each other
        let n = 0
        const lines = held.map(a => '"$0" ctl ' + a.map(() => '"${' + (++n) + '}"').join(" "))
        Quickshell.execDetached(["sh", "-c", lines.join("; "), deckBin].concat(...held))
        held = []
    }
    function dropHeld() { if (!alive && known && waits !== "starting" && held.length) refuse() }
    onWaitsChanged: dropHeld()
    onKnownChanged: dropHeld()

    // A jump in the track: shown at once, then Deck's state catches up
    function seek(fraction) {
        if (!info || duration <= 0) return
        const ms = Math.round(Math.max(0, Math.min(1, fraction)) * duration)
        info = Object.assign({}, info, { position_ms: ms })
        updatedMs = Date.now(); nowMs = updatedMs
        ctl(["seek", String(ms)])
    }
    // Next takes the queue's first track, which leaves the queue at once, but Deck tells the new track only once the
    // player has it: until then the queue's top row shows the track that is coming
    property var pendingNext: null
    Timer { id: pendingWait; interval: 5000; onTriggered: root.pendingNext = null }
    onInfoChanged: if (pendingNext && info && info.track_uri === pendingNext.uri) pendingNext = null
    function next() {
        if (queue.length) { pendingNext = queue[0]; pendingWait.restart() }
        ctl(["next"])
    }
    // Enter or a double click on a queued track (#5258): Deck has no command to jump into its queue, so the tracks
    // before it leave the queue (skipped, as in Spotify) and Next takes it, playing at once even from a pause; what
    // was queued after it and the album or radio go on after it. One shell runs the calls in order, as each `deck ctl`
    // returns only once its line is on Deck's socket: separate processes could let Next overtake an unqueue.
    function playQueued(index) {
        if (index < 0 || index >= queue.length) return
        pendingNext = queue[index]; pendingWait.restart()
        optimistic = Object.assign({}, optimistic, { playing: true })
        Quickshell.execDetached(["sh", "-c", 'for i in $(seq "$1"); do "$0" ctl unqueue 0 || exit; done; "$0" ctl next',
                                 win.deckBin, String(index)])
        settle.restart()
    }
    function startDeck() {
        Quickshell.execDetached([windowBin, "player"])
        waits = "starting"          // at once; the next look tells how it went
    }
}
