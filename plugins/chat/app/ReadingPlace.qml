import QtQuick
import Quickshell
import Quickshell.Io

// Where each channel and conversation was read on this computer (#5228): the message at the view's top, by its time,
// sender and words (not pixels: the rows' heights change with the window), and how far it was past the top. Kept in
// places.json in chatd's folder, so switching channels and reopening Chat both come back to it. A conversation left at
// its end has none: it opens at the end, or at the New line. The read marker (soju's, the Hub's: what every device
// follows) leads: a place saved before the marker moved on elsewhere is not used (ConversationView.arrive).
Item {
    id: root
    // chatd's folder (backend/chatd.py's --home)
    readonly property string dir: Quickshell.env("CHAT_HOME") || (Quickshell.env("XDG_DATA_HOME") || Quickshell.env("HOME") + "/.local/share") + "/nightdrive/chat"
    readonly property int most: 300        // the conversations kept: the oldest saved go first
    property var places: ({})

    FileView {
        id: file
        path: root.dir + "/places.json"
        blockLoading: true                 // read before the first conversation opens, which looks for its place
        blockWrites: true                  // the last one, on quitting, is on the disk before the process ends
        atomicWrites: true                 // and one cut short leaves the old file, not half of it
        printErrors: false                 // none yet
        onLoaded: { try { const d = JSON.parse(text()); root.places = d && typeof d === "object" ? d : {} } catch (e) {} }
    }
    Timer { id: soon; interval: 600; onTriggered: root.write() }

    function get(id) { return id && places[id] ? places[id] : null }
    // A place, or null for the end; written a moment later, so a scroll is one write
    function put(id, place) {
        if (!id) return
        const old = places[id]
        if (!place && !old) return
        if (place && old && old.time === place.time && old.from === place.from && Math.abs(old.off - place.off) < 1
            && old.marker === place.marker) return
        const p = Object.assign({}, places)
        if (place) p[id] = Object.assign({ saved: new Date().toISOString() }, place)
        else delete p[id]
        const ids = Object.keys(p)
        if (ids.length > most) {
            ids.sort((a, b) => (p[a].saved || "") < (p[b].saved || "") ? -1 : 1)
            for (const k of ids.slice(0, ids.length - most)) delete p[k]
        }
        places = p
        soon.restart()
    }
    function write() {
        soon.stop()
        file.setText(JSON.stringify(places) + "\n")
    }
    // Switching away: written at once, as the window may close next
    function flush() { if (soon.running) write() }
    // chatd makes it (0700) too, but may come second: the places hold the start of private lines
    Component.onCompleted: Quickshell.execDetached(["mkdir", "-p", "-m", "700", dir])
    Component.onDestruction: flush()
}
