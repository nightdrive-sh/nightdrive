import QtQuick
import Quickshell
import qs.kit

// Where Recorder is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the picked recording, its
// page in a narrow window, how far it was played (paused: nothing plays or records by itself), the list's and the
// transcript's scroll, and the recordings shown over a recording being made. There is no sidebar, so nothing stays after
// the user closed the window: the next start is on the newest recording, as is one whose recording is gone (Store).
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var store
    required property var player          // AppAudio
    required property var list            // RecordingList
    required property var transcript      // TranscriptView
    readonly property int playedStep: 5   // seconds: while it plays the place is written this often, not all the time

    function close() { place.close() }
    function leave() { place.leave() }

    property var kept: null
    KeepScroll { id: rows; view: root.list.view; ids: root.store.recordings.map(r => r.name); of: root.store.folder }
    KeepScroll { id: text; view: root.transcript.view; of: root.store.picked }

    AppPlace {
        id: place
        name: "recorder"
        wait: true
        rest: ({})
        state: {
            const w = root.win, p = root.player
            return {
                recording: root.store.picked, page: w.onePane && w.viewOpen, expanded: w.expanded && !root.store.idle,
                at: p.playing ? Math.floor(p.position / root.playedStep) * root.playedStep : p.position,
                scroll: rows.place, text: text.place
            }
        }
        onLoaded: k => {
            if (!k || !k.recording) { done(); return }
            root.kept = k
            root.store.picked = k.recording     // before the list is read, which leaves it if it is there
            root.win.expanded = !!k.expanded    // before the status too, or the window would be the strip for a moment
            root.putBack()
        }
    }
    Connections {
        target: root.store
        function onLoadedChanged() { root.putBack() }
        function onToldChanged() { if (root.store.idle) root.win.expanded = false }
    }
    function putBack() {
        const k = kept
        if (!k || !store.loaded) return
        kept = null
        if (store.picked === k.recording) {
            player.position = Math.max(0, Math.min(k.at || 0, player.duration))
            page = !!k.page
            sizing.restart()
            openPage()
            text.resume(k.text)
        }
        Qt.callLater(() => { rows.resume(k.scroll); place.done() })     // the pick took the list to itself
    }
    // The window gets its own size a moment after the start, and a change to one pane closes the page
    property bool page: false
    Timer { id: sizing; interval: 1500 }
    function openPage() { if (page && win.onePane) win.viewOpen = true }
    Connections { target: root.win; function onOnePaneChanged() { if (sizing.running) Qt.callLater(root.openPage) } }
}
