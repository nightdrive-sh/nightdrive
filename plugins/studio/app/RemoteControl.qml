import QtQuick
import Quickshell
import Quickshell.Io
import "remote.js" as Remote

// Studio's end of the control surface on an iPad (#5292, #5726): a Unix socket Companion's server connects to
// (config/companion/lib/studiolive.py), one connection for each page that has it open. Out go the song's parts as they
// change (remote.js parts), in come its fingers' changes, which use the same functions of Song.qml as the window's own
// controls. JSON lines both ways; the messages are told in config/companion/protocol.md › Studio's control surface.
//
// One drag is one undo step, however many messages it takes and with several fingers down: `held` in a message says
// fingers are still on the glass after it. The step ends when the last page lets go, when its connection does, and when
// it has said nothing for holdFor (a page repeats itself while held; one whose Wi-Fi went keeps its connection a while).
Item {
    id: remote
    required property Item studio
    required property QtObject song
    required property QtObject engine
    required property QtObject recorder

    readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR") || ""
    property string path: runtime ? runtime + "/nightdrive/studio-remote.sock" : ""
    readonly property int stateEvery: 30       // ms between two changes told: a drag's every step would be too many
    readonly property int levelsEvery: 100
    readonly property int holdFor: 3000
    readonly property int claimEvery: 5000

    // ---- The pages connected: each its socket's own object (below), kept while connected
    property var pages: []
    function joined(page) { if (pages.indexOf(page) >= 0) return; pages = pages.concat([page]); page.tell(now) }
    function parted(page) { pages = pages.filter(p => p !== page); page.held = false; settle() }

    // ---- Out. Worked out only while a page is there; another song's `era` goes with every message
    readonly property var now: pages.length === 0 ? null
        : Remote.parts(song.project, song.picked, engine, transport, song.undoStack.length > 0, song.redoStack.length > 0)
    readonly property var transport: ({ playing: engine.playing, recording: studio.recording, counting: studio.counting,
                                        countLeft: studio.countLeft, metronome: studio.metronome })
    readonly property var told: [now, song.era]
    onToldChanged: if (now && !pace.running) { tellAll(); pace.start() } else late = true
    property bool late: false                  // changed since the last telling
    function tellAll() { late = false; for (const p of pages) p.tell(now) }
    Timer { id: pace; interval: remote.stateEvery; onTriggered: if (remote.late && remote.now) { remote.tellAll(); restart() } }

    Timer {
        interval: remote.levelsEvery
        repeat: true
        running: remote.pages.some(p => p.levels)
        onTriggered: {
            for (const p of remote.pages) if (p.levels) p.say({ ev: "levels", levels: remote.engine.levels, peak: remote.engine.peak })
        }
    }

    // ---- The drag's undo step. `own`: Song's gesture is ours to end, not a mouse's or a recording pass's we joined
    property bool own: false
    readonly property bool held: pages.some(p => p.held)
    function begin() {
        // A keyboard's knob that came to rest meanwhile ended the gesture for both: a new one for what comes next
        if (!song.gesture) { song.beginGesture(); own = true }
    }
    function settle() {
        if (!own || pages.some(p => p.held)) return
        own = false
        song.endGesture()
    }
    // The song replaced under the drag (undo, another opened): what follows is a step of its own
    Connections {
        target: remote.song
        function onEraChanged() { if (remote.own) { remote.own = false; remote.song.endGesture() } }
    }
    Timer {
        interval: 500; repeat: true; running: remote.held
        onTriggered: {
            const since = Date.now() - remote.holdFor
            for (const p of remote.pages) if (p.held && p.heardAt < since) p.held = false
            remote.settle()
        }
    }

    // ---- In
    function take(page, line) {
        let msg = null
        try { msg = JSON.parse(line) } catch (e) { }
        if (!msg || typeof msg !== "object") { page.say({ ev: "answer", error: "Not JSON" }); return }
        page.heardAt = Date.now()
        const was = song.era
        const got = Remote.read(msg, { era: song.era, project: song.project, picked: song.picked, kits: engine.kits, programs: engine.programs })
        if (typeof msg.levels === "boolean") page.levels = msg.levels
        // Fingers are down or up whatever became of the changes
        page.held = msg.held === true
        if (!got.error) {
            // A drag's changes, or one message's, are one step
            if (got.changes.some(Remote.edits)) begin()
            for (const c of got.changes) apply(c)
        }
        settle()
        // An undo's new era before its answer, so the page's next change is for the song as it is now. The answer has no
        // era of its own: a page that took it from a refusal would send another song's values to this one
        if (song.era !== was) tellAll()
        page.say({ ev: "answer", id: msg.id, error: got.error, stale: got.stale })
    }
    function apply(c) {
        if (c.do === "button") recorder.button(c.name)
        else if (c.do === "pick") song.pick(c.index)
        else if (c.do === "track") song.setTrack(c.index, c.values)
        else if (c.do === "synth") song.setSynth(c.index, c.values)
        else if (c.do === "fm") song.setFm(c.index, c.values)
        else if (c.do === "sound") song.setSound(c.index, c.values)
        // `own` (true): the track's chain, even with a note effect's tab open in the window (Song.groupOf)
        else if (c.do === "effect") song.editEffects(c.index, list => {
            const fx = list[c.effect]
            fx.params = Object.assign({}, fx.params, c.values)
            if (c.on !== undefined) fx.on = c.on
        }, true)
        // Heard as the window's own knob is, once it rests (and not while a key is down or the song plays)
        if ((c.sounds || c.do === "synth" || c.do === "fm" || c.do === "sound") && c.index === song.picked) hearSoon.restart()
    }
    Timer {
        id: hearSoon
        interval: 120
        onTriggered: if (remote.studio.track) remote.studio.hearChange(remote.studio.track.kind === "drums" ? 36 : 60)
    }

    // ---- The socket. A second Studio (a branch tried beside the user's own) leaves it to the first and takes it once
    // that one has closed: a socket left behind by one that died answers no one, and is taken at once
    function claim() { if (path && !server.active && !probe.connected) probe.connected = true }
    Component.onCompleted: if (path) folder.running = true
    Process { id: folder; command: ["mkdir", "-p", "-m", "700", remote.runtime + "/nightdrive"]; onExited: remote.claim() }
    Timer { interval: remote.claimEvery; repeat: true; running: remote.path !== "" && !server.active; onTriggered: remote.claim() }
    Socket {
        id: probe
        path: remote.path
        onConnectedChanged: if (connected) connected = false
        // Refused (0) or no such file (2): no Studio there. Any other trouble is a live one's, which keeps it
        onError: error => { if ((error === 0 || error === 2) && !server.active) server.active = true }
    }
    SocketServer {
        id: server
        path: remote.path
        handler: Socket {
            id: page
            property var sent: ({})            // each part as last told, so only what changed goes
            property bool held: false
            property bool levels: false
            property double heardAt: 0
            function say(obj) { if (connected) { write(JSON.stringify(obj) + "\n"); flush() } }
            function tell(parts) {
                const out = {}
                let any = sent.era !== remote.song.era
                for (const k in parts) {
                    const s = JSON.stringify(parts[k])
                    if (sent[k] !== s) { sent[k] = s; out[k] = parts[k]; any = true }
                }
                sent.era = remote.song.era
                if (any) say({ ev: "state", era: remote.song.era, parts: out })
            }
            parser: SplitParser { onRead: line => remote.take(page, line) }
            onConnectedChanged: connected ? remote.joined(page) : remote.parted(page)
            Component.onCompleted: if (connected) remote.joined(page)
            Component.onDestruction: if (remote.pages.indexOf(page) >= 0) remote.parted(page)
        }
    }
}
