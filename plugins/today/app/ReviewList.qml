import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The review: the day's name and what it has over the list (AppPageHeader), Ask Claude and Settings at its right, then
// the picked view's rows (ItemRow): headings, items and notes in one list.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    property bool active: false
    property bool navShown: true
    readonly property alias view: list
    signal showNav()
    signal askClaude()
    signal settings()
    readonly property bool narrow: width < 560

    function title() {
        const d = store.data ? store.data.date : new Date()
        return Regional.format(d, "long").replace(/\d{4}/, "").replace(/[, ]+$/, "").trim() || "Today"
    }
    function subtitle() {
        if (store.loading && !store.data) return "Reading your day…"
        if (store.error) return store.error
        if (!store.data) return ""
        return (width < 900 ? shortSummary(store.data.counts || {}) : store.data.summary) || ""
    }
    // A narrow header has room for the numbers and a word each, not the summary's phrases
    function shortSummary(n) {
        const parts = [["events", "event", "events"], ["tasks", "task", "tasks"], ["needs", "needs you", "need you"],
                       ["mail", "mail", "mail"], ["inbox", "Inbox", "Inbox"], ["sessions", "session", "sessions"]]
        return parts.filter(p => n[p[0]]).map(p => n[p[0]] + " " + (n[p[0]] === 1 ? p[1] : p[2])).join(" · ") || "A clear day"
    }
    Connections {
        target: root.store
        function onIndexChanged() { if (root.store.index >= 0) list.positionViewAtIndex(root.store.index, ListView.Contain) }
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
            AppIconButton {
                visible: !root.navShown
                c: root.c; glyph: "panel-left"; tip: "Views"; keys: "Tab"; tipAlign: "right"
                onClicked: root.showNav()
            }
            AppButton {
                c: root.c; glyph: "sparkles"; label: root.narrow ? "" : "Ask Claude"
                tip: "A review of the day from Claude, in Ask Claude"; keys: "⇧C"
                onClicked: root.askClaude()
            }
            AppIconButton {
                c: root.c; glyph: "settings"; tip: "Settings"; keys: "⌘,"; tipAlign: "right"
                onClicked: root.settings()
            }
        }

        ListView {
            id: list
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: root.c.inset
            Layout.rightMargin: root.c.inset
            Layout.topMargin: 6
            clip: true
            spacing: 1
            model: root.store.rows
            boundsBehavior: Flickable.StopAtBounds
            highlightFollowsCurrentItem: false
            delegate: ItemRow {
                c: root.c
                narrow: root.narrow
                whenWidth: root.narrow ? 0 : 84
                selected: index === root.store.index
                active: root.active
                onPicked: { root.store.pick(index); list.forceActiveFocus() }
                onOpened: root.store.open(index)
            }
            footer: Item { width: 1; height: 18 }
        }
    }

    AppEmpty {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 40
        visible: root.store.rows.count === 0 && !root.store.loading
        c: root.c
        danger: root.store.error !== ""
        title: root.store.error ? "Can't read your day" : "Nothing to show"
        text: root.store.error ? root.store.error
            : "Today gathers Calendar, Tasks, Mail, Inbox and your Claude sessions: none of them is installed."
    }
}
