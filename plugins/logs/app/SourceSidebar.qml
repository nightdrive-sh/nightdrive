import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sources, as `logs sources` lists them, in the order one looks for them: all of your units, the system journal and
// the signals first (1–3), then the log files (+ adds one, or another computer's log), the web servers' (Apache, nginx,
// PHP-FPM: their services and logs; a lock on one only root may read), the containers (docker's and podman's, running
// ones first), the other computers' logs, Nightdrive's own units and the rest of your units, the last five folding. From the keyboard (Tab, h or ←: shell.qml): j k and 1–9 pick and open, l o ⏎ → Esc or
// Tab back to the entries (the newest picked), n adds a file or a remote log, d takes out one you added, a turns its log.error on or off.
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false
    property bool ownOpen: true                 // Nightdrive's units unfolded
    property bool unitsOpen: false              // the other units folded: there are dozens
    property bool containersOpen: true
    property bool remoteOpen: true
    property bool webOpen: true
    signal done()
    signal chosen()                             // a click opened a source: a narrow window shows the entries again
    signal addFile()
    signal removeFile(var source)
    signal alertToggled()
    title: "Logs"

    readonly property var topIds: ["journal:user", "journal:system", "signals"]
    readonly property var files: store.sources.filter(s => s.group === "Files")
    readonly property var web: store.sources.filter(s => s.group === "Web")
    readonly property var own: store.sources.filter(s => s.group === "Nightdrive")
    readonly property var units: store.sources.filter(s => s.group === "Journal" && s.id !== "journal:user")
    readonly property var boxes: store.sources.filter(s => s.group === "Containers")
    readonly property var remote: store.sources.filter(s => s.group === "Remote")
    readonly property var pinned: topIds.map(id => store.sources.find(s => s.id === id)).filter(s => s)
    // Every row in sight, in order: what j k and 1–9 step through
    readonly property var rows: pinned.concat(files, webOpen ? web : [], containersOpen ? boxes : [],
                                              remoteOpen ? remote : [], ownOpen ? own : [], unitsOpen ? units : [])
    readonly property int current: rows.findIndex(s => s.id === store.source)

    // A unit's name without what every one of the group has: nightdrive-mail-sync.service is "mail-sync"
    function label(s) {
        if (s.id === "journal:user") return "All your units"
        if (s.kind !== "journal" || s.id === "journal:system") return s.title
        return s.title.replace(/^nightdrive-/, "").replace(/\.service$/, "")
    }
    function glyph(s) {
        return s.id === "journal:user" ? "layers" : s.id === "journal:system" ? "server" : s.kind === "signals" ? "radio"
            : s.kind === "file" ? (s.denied ? "lock" : s.missing ? "file-warning" : "file-text")
            : s.kind === "docker" || s.kind === "podman" ? "box" : s.kind === "ssh" ? "globe"
            : s.title.endsWith(".timer") ? "clock" : "cog"
    }
    // By the keys: the open one again (at an end, a first g) would only read it anew
    function go(i) { if (i !== current) openAt(i) }
    function stepView(d) { if (rows.length) go(Math.max(0, Math.min(rows.length - 1, current + d))) }      // Ctrl ↑ ↓ from the entries
    function openAt(i) { if (i >= 0 && i < rows.length) store.open(rows[i].id) }

    NavKeys { id: navKeys }

    Keys.onPressed: e => {
        root.c.moved(e)
        const i = navKeys.row(e, current, rows.length)
        const del = navKeys.plain(e) ? e.text === "d" || e.key === Qt.Key_Delete
            : e.key === Qt.Key_Backspace && !(e.modifiers & Qt.AltModifier)        // ⌘⌫
        if (i >= 0) go(i)
        else if (navKeys.leaves(e)) root.done()
        else if (navKeys.plain(e) && e.text === "n") root.addFile()
        else if (navKeys.plain(e) && e.text === "a") root.alertToggled()
        else if (del) { if (store.current && !e.isAutoRepeat) root.removeFile(store.current) }
        else return
        e.accepted = true
    }

    component SourceRow: AppNavRow {
        required property var modelData
        c: root.c
        glyph: root.glyph(modelData)
        label: root.label(modelData)
        selected: root.store.source === modelData.id
        active: root.active
        // A file not there yet, a container that isn't running: in sight, but quiet
        glyphColor: modelData.missing || modelData.denied || modelData.running === false ? root.c.faint : selected ? root.c.accent : root.c.dim
        onClicked: { root.store.open(modelData.id); root.chosen() }
    }

    Repeater { model: root.pinned; delegate: SourceRow {} }

    AppNavSection {
        c: root.c; text: "Files"; glyph: "plus"; tip: "Add a log file"; keys: "n"
        Layout.topMargin: 14
        onClicked: root.addFile()
    }
    Repeater { model: root.files; delegate: SourceRow {} }

    AppNavSection {
        visible: root.web.length > 0
        c: root.c; text: "Web"; folds: true; open: root.webOpen
        Layout.topMargin: 14
        onToggled: root.webOpen = !root.webOpen
    }
    Repeater { model: root.webOpen ? root.web : []; delegate: SourceRow {} }

    AppNavSection {
        visible: root.boxes.length > 0
        c: root.c; text: "Containers"; folds: true; open: root.containersOpen
        Layout.topMargin: 14
        onToggled: root.containersOpen = !root.containersOpen
    }
    Repeater { model: root.containersOpen ? root.boxes : []; delegate: SourceRow {} }

    AppNavSection {
        visible: root.remote.length > 0
        c: root.c; text: "Remote"; folds: true; open: root.remoteOpen
        Layout.topMargin: 14
        onToggled: root.remoteOpen = !root.remoteOpen
    }
    Repeater { model: root.remoteOpen ? root.remote : []; delegate: SourceRow {} }

    AppNavSection {
        c: root.c; text: "Nightdrive"; folds: true; open: root.ownOpen
        Layout.topMargin: 14
        onToggled: root.ownOpen = !root.ownOpen
    }
    Repeater { model: root.ownOpen ? root.own : []; delegate: SourceRow {} }

    AppNavSection {
        c: root.c; text: "Your units"; folds: true; open: root.unitsOpen
        Layout.topMargin: 14
        onToggled: root.unitsOpen = !root.unitsOpen
    }
    Repeater { model: root.unitsOpen ? root.units : []; delegate: SourceRow {} }
    Item { Layout.fillHeight: true }
}
