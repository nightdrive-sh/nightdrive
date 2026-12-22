import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The open source's entries, oldest at the top and the newest at the end, as a terminal shows a log: its name and how
// many entries over the filter (FilterBar), then a row each (EntryRow). While following, the list keeps to its end as
// entries come; scrolling up or picking a row stops it (f, End or ⇧G follow again), and the header counts what came
// meanwhile.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    property bool active: false                 // the keys are here: the picked row has the kit's frame
    property bool navShown: true
    readonly property alias view: list
    readonly property alias filter: filterBar
    signal searchDone(bool clear)
    signal showNav()
    signal alertToggled()                            // the header's bell (shell.qml's toggleAlert)
    signal rowMenu(Item row, int index, point pos)   // a right click on a row (shell.qml's EntryMenu)
    readonly property bool narrow: width < 560

    function title() {
        const s = store.current
        if (!s) return "Logs"
        if (s.id === "journal:user") return "All your units"
        return s.kind === "journal" && s.id !== "journal:system" ? s.title.replace(/^nightdrive-/, "").replace(/\.service$/, "") : s.title
    }
    function subtitle() {
        const s = store.current
        const what = !s ? "" : s.kind === "file" ? (s.path || "") : s.kind === "signals" ? "The signal bus, as it passes"
            : s.id === "journal:system" ? "The system journal" : s.id === "journal:user" ? "Every user unit's journal"
            : s.kind === "docker" || s.kind === "podman" ? (s.kind === "docker" ? "Docker" : "Podman") + " container"
                + (s.image ? ", " + s.image : "") + (s.running === false ? ", stopped" : "")
            : s.kind === "ssh" ? "Over ssh, read only: " + s.id.slice(4) : s.title
        const n = store.shown.count, all = store.all.length
        const count = store.loading ? "loading…" : n === all ? n + (n === 1 ? " entry" : " entries") : n + " of " + all + " entries"
        const live = store.following ? "following" : store.unseen ? store.unseen + " new below" : "paused"
        const marked = store.markCount ? store.markCount + " marked" : ""
        return [what, count, marked, live].filter(t => t).join("  ·  ")
    }

    // A click picks the row and lets go of the marks; ⇧ marks the span from the anchor (⌘⇧ beside the marks), ⌘ or Ctrl
    // marks or unmarks the one row, as in Files
    function clicked(i, m) {
        const cmd = (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        store.following = false
        if (m & Qt.ShiftModifier) store.markTo(i, cmd)
        else if (cmd) { store.toggleMark(i); store.pick(i) }
        else { store.clearMarks(); store.pick(i) }
        list.forceActiveFocus()
    }

    // The list keeps to its end while following
    Connections {
        target: root.store
        function onAdded() { if (root.store.following) Qt.callLater(() => list.positionViewAtEnd()) }
        function onIndexChanged() { if (root.store.index >= 0) list.positionViewAtIndex(root.store.index, ListView.Contain) }
        function onFollowingChanged() { if (root.store.following) { root.store.unseen = 0; list.positionViewAtEnd() } }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        AppPageHeader {
            id: header
            Layout.fillWidth: true
            c: root.c
            title: root.title()
            subtitle: root.subtitle()
            AppHeaderButton {
                visible: !root.navShown
                c: root.c; glyph: "panel-left"; tip: "Sources"; keys: "Tab"; tipAlign: "right"
                onClicked: root.showNav()
            }
            AppHeaderButton {
                visible: !!root.store.current && root.store.current.kind !== "signals"
                readonly property bool on: !!root.store.current && !!root.store.current.alert
                c: root.c; glyph: on ? "bell-ring" : "bell"; tipAlign: "right"; keys: "a"
                glyphColor: on ? root.c.accent : root.c.dim
                tip: on ? "Its errors send log.error (a notification by default): stop" : "Send log.error on its errors (a notification by default)"
                onClicked: root.alertToggled()
            }
            AppButton {
                c: root.c; large: true; glyph: root.store.following ? "pause" : "arrow-down-to-line"
                label: root.narrow ? "" : root.store.following ? "Pause" : "Follow"
                tip: root.store.following ? "Stop at what is on show" : "Keep to the newest"; keys: "f"
                onClicked: root.store.following = !root.store.following
            }
        }

        FilterBar {
            id: filterBar
            Layout.fillWidth: true
            Layout.leftMargin: header.indent
            Layout.rightMargin: header.indent
            Layout.topMargin: 14
            Layout.bottomMargin: 10
            c: root.c
            store: root.store
            compact: root.width < 720
            onSearchDone: clear => root.searchDone(clear)
        }

        ListView {
            id: list
            TouchScroll { view: list }
            // A plain click on the free space lets go of the marks (#4949)
            AppBlankTap { view: list; onBlank: root.store.clearMarks() }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: root.c.inset
            Layout.rightMargin: root.c.inset
            clip: true
            spacing: 1
            model: root.store.shown
            boundsBehavior: Flickable.StopAtBounds
            highlightFollowsCurrentItem: false
            // A scroll by hand decides: up stops following, back down to the end follows again
            onMovementEnded: root.store.following = atYEnd
            onFlickEnded: root.store.following = atYEnd
            delegate: EntryRow {
                c: root.c
                store: root.store
                narrow: root.narrow
                whoWidth: !root.store.mixed ? 0 : root.width < 900 ? 130 : 190
                active: root.active
                border.color: selected && active ? root.c.frame : "transparent"
                onPicked: m => root.clicked(index, m)
                onToggled: root.store.toggle(index)
                onMenu: pos => root.rowMenu(this, index, pos)
            }
            footer: Item { width: 1; height: 14 }
        }
    }

    AppEmpty {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 60
        visible: root.store.shown.count === 0 && !root.store.loading
        c: root.c
        danger: root.store.error !== ""
        title: root.store.error ? "Can't read it" : root.store.all.length ? "Nothing matches the filter" : "Nothing here yet"
        text: root.store.error ? root.store.error
            : root.store.all.length ? ""        // the keys as caps, under it
            : root.store.current && root.store.current.missing ? "The file isn't there (yet): it shows once it is written."
            : "What comes is shown as it comes."
        // Nothing matches the filter: what lets the entries back in
        KeyCap {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !root.store.error && root.store.all.length > 0
            c: root.c
            keys: "Esc {clears the words}  e {shows another level}"
        }
    }
}
