import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sources, as `logs sources` lists them, in the order one looks for them: all of your units, the system journal and
// the signals first (1–3), then the log files (+ adds one, or another computer's log), the web servers' (Apache, nginx,
// PHP-FPM: their services and logs; a lock on one only root may read), the containers (docker's and podman's, running
// ones first), the other computers' logs, Nightdrive's own units and the rest of your units, the last five folding. From the keyboard (Tab, h or ←: shell.qml): j k and 1–9 pick and open, l ⏎ → Esc or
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
    function step(d) {
        if (!rows.length) return
        const i = current < 0 ? (d > 0 ? 0 : rows.length - 1) : Math.max(0, Math.min(rows.length - 1, current + d))
        store.open(rows[i].id)
    }
    // The open source's row in sight, as j k step past the sidebar's edge
    Connections {
        target: root.store
        function onSourceChanged() { Qt.callLater(root.reveal) }
    }
    function reveal() {
        for (const r of column.children) {
            if (!r.modelData || r.modelData.id !== root.store.source) continue
            if (r.y < flick.contentY) flick.contentY = r.y
            else if (r.y + r.height > flick.contentY + flick.height) flick.contentY = r.y + r.height - flick.height
            return
        }
    }
    function openAt(i) { if (i >= 0 && i < rows.length) store.open(rows[i].id) }

    Keys.onPressed: e => {
        const k = e.key
        root.c.moved(e)
        if (k === Qt.Key_Down || k === Qt.Key_J) step(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) step(-1)
        else if (k === Qt.Key_Home) step(-rows.length)
        else if (k === Qt.Key_End) step(rows.length)
        else if (k >= Qt.Key_1 && k <= Qt.Key_9 && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)))
            openAt(k - Qt.Key_1)                                  // as in the entries, rather than nothing (#4435)
        else if (e.text === "n") root.addFile()
        else if (e.text === "a") root.alertToggled()
        else if (e.text === "d" || k === Qt.Key_Delete) { if (store.current) root.removeFile(store.current) }
        else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Right].indexOf(k) >= 0
                 || e.text === "l" || e.text === "h") root.done()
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

    Flickable {
        id: flick
        TouchScroll { view: flick }
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentHeight: column.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ColumnLayout {
            id: column
            width: flick.width
            spacing: 2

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

            Item { implicitHeight: 12 }
        }
    }
}
