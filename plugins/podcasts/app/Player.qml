import QtQuick
import Quickshell
import Quickshell.Io

// The sound: one episode at a time through lib/play.py (ffmpeg into PipeWire). A pause ends it and keeps the place, a
// seek starts it again elsewhere, as the kit's AppAudio does; the place is what ffmpeg says it has played, as a stream
// waits for the network.
//
// The place is saved as it starts, every half minute, and at each pause, seek and end, for the Hub to carry; a pause and
// the window closing send it at once. While this one is paused the place shown is the saved one, so what the phone played
// further is gone on from. Started on another device meanwhile, it stops here: one place, one listener.
Item {
    id: root
    required property var store
    property bool playing: false
    property bool loading: false            // started, no sound yet
    property string id: ""                  // the episode the sound is of
    property real at: 0                     // where it is, while own
    property real length: 0                 // its real length, once known
    property bool own: false                // at is newer than the saved place
    property double since: 0                // when it was started here (ms)
    readonly property var episode: store.now
    readonly property bool mine: own && !!episode && episode.id === id
    readonly property real position: mine ? at : episode ? episode.place : 0
    readonly property real duration: episode ? (episode.id === id && length) || episode.secs || 0 : 0
    readonly property real progress: duration > 0 ? Math.min(1, position / duration) : 0
    // The device it plays on, when that isn't this one: its place was saved there a moment ago
    property double clock: Date.now()
    Timer { interval: 10000; repeat: true; running: root.elsewhere !== ""; onTriggered: root.clock = Date.now() }
    readonly property string elsewhere: !playing && episode && !episode.played && episode.by && episode.by !== store.host
                                        && Math.max(clock, since) - episode.at < 90000 ? episode.by : ""
    property bool asked: false
    // Another one is being started (Acts), which takes a moment: for the media keys it plays on, and a pause meanwhile
    // (the headset taken off just then) has that one wait
    property bool coming: false
    signal failed(string why)
    signal ended(string id)
    signal sought()                         // its place was moved, not played on to
    signal takenOver(string device)

    // The place of e, for its row and its page
    function placeOf(e) { return e && episode && e.id === episode.id ? position : e ? e.place : 0 }
    function secsOf(e) { return e && episode && e.id === episode.id && duration ? duration : e ? e.secs : 0 }
    function plays(e) { return playing && !!e && e.id === id }

    // What the store says plays (store.now), from its place on, or from the start when that is at its very end
    function play() {
        const e = episode
        coming = false
        asked = !e && !store.ready          // as the window opens (`podcasts play`): once it knows what plays
        if (!e) { if (store.ready) failed("there is nothing to go on with"); return }
        const from = position
        if (e.id !== id) length = 0
        id = e.id
        at = duration > 0 && from > duration - 3 ? 0 : from
        own = true
        since = Date.now()
        playing = true
        begin()
        save()
    }
    function pause() {
        asked = false
        coming = false
        if (!playing) return
        halt()
        save(true)
    }
    function toggle() { if (playing || coming) pause(); else play() }
    function seek(t) {
        const e = episode
        if (!e) return
        if (id !== e.id) { length = 0; id = e.id }
        at = Math.max(0, duration ? Math.min(duration - 1, t) : t)
        own = true
        if (playing) begin()
        sought()
        soon.restart()                      // a few skips in a row are one save
    }
    function skip(d) { seek(position + d) }
    // Without a word of where it was: it ended, or goes on elsewhere
    function halt() {
        playing = false
        loading = false
        again = false
        if (proc.running) proc.signal(9)
    }

    function placed() { return ["place", id, at.toFixed(1)].concat(length ? ["--length", String(Math.round(length))] : []) }
    function save(push) {
        soon.stop()
        if (!own || !id) return
        const was = at
        store.run([placed().concat(push ? ["--push"] : [])], () => { if (!root.playing && root.at === was && !soon.running) root.own = false })
    }
    Timer { id: soon; interval: 700; onTriggered: root.save(!root.playing) }
    Timer { interval: 30000; repeat: true; running: root.playing && !root.loading; onTriggered: root.save() }
    // The window goes: the last word outlives it
    function leave() {
        if (own && id) Quickshell.execDetached(store.command.concat(placed(), ["--push"]))
        halt()
        own = false
    }

    Connections {
        target: root.store
        function onViewed() {
            const e = root.store.now
            if (root.asked) { root.play(); return }
            if (!root.playing) { root.clock = Date.now(); return }
            if (!e || e.id !== root.id) {
                // Another one on another device (one started here is halted first), or marked as played
                root.halt()
                if (e) { root.save(); root.takenOver(e.by !== root.store.host ? e.by : "") }
                root.own = false
            } else if (e.by !== root.store.host && e.at > root.since) {
                root.halt()
                root.own = false
                root.takenOver(e.by)
            }
        }
    }

    property bool again: false              // the process ending is a seek's: another starts
    function begin() {
        loading = true
        if (proc.running) { again = true; proc.signal(9); return }
        proc.said = ""
        proc.done = false
        proc.command = ["python3", Quickshell.shellDir + "/../lib/play.py", id, at.toFixed(2)]
        proc.running = true
    }
    Process {
        id: proc
        property string said: ""
        property bool done: false
        stdout: SplitParser {
            onRead: line => {
                if (root.again || !root.playing) return
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.secs) root.length = d.secs
                if (d.at !== undefined) { root.at = d.at; root.loading = false }
                if (d.error) proc.said = d.error
                if (d.end) proc.done = true
            }
        }
        stderr: SplitParser { onRead: line => console.warn("play.py: " + line) }
        onExited: {
            if (root.again) { root.again = false; root.begin(); return }
            if (!root.playing) return       // paused
            root.playing = false
            root.loading = false
            if (done) { root.own = false; root.ended(root.id); return }
            root.save(true)
            root.failed(said || "the player ended")
        }
    }
    Component.onDestruction: if (proc.running) proc.signal(9)
}
