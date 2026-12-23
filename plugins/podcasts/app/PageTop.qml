import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// The top of the page: a list's name and what is in it, or, on a podcast's or an episode's page (whose own name comes
// under this), the way back
Item {
    id: root
    required property QtObject c
    required property var win
    required property Places places
    property real indent: 0
    property bool sidebarShown: true
    signal sidebarAsked()
    readonly property var store: win.store
    readonly property bool list: places.view === "new" || places.view === "queue" || places.view === "search" || places.view === "foryou"
    implicitHeight: list ? head.implicitHeight : places.trail.length || !sidebarShown ? 58 : c.top

    AppPageHeader {
        id: head
        visible: root.list
        width: parent.width
        c: root.c
        indent: root.indent
        subtitleRoom: false
        title: root.places.view === "queue" ? "Up Next" : root.places.view === "search" ? "Search" : root.places.view === "foryou" ? "For you" : "New episodes"
        subtitle: {
            const q = root.store.queue
            if (root.places.view !== "queue" || !q.length) return ""
            const secs = q.reduce((n, e) => n + Math.max(0, root.win.player.secsOf(e) - root.win.player.placeOf(e)), 0)
            return Words.count(q.length, "episode") + (secs ? "  ·  " + Words.length(secs) : "")
        }
        AppHeaderButton { c: root.c; visible: !root.sidebarShown; glyph: "panel-left"; tip: "Sidebar"; keys: "Tab"; onClicked: root.sidebarAsked() }
        AppHeaderButton {
            c: root.c
            visible: root.places.view === "new" && root.store.podcasts.length > 0
            spinning: root.store.fetching
            glyph: "refresh-cw"; tip: "Fetch new episodes"; keys: "⌘R"
            onClicked: root.win.fetch()
        }
    }
    AppButton {
        visible: !root.list && root.places.trail.length > 0
        x: root.indent - 12; y: 14
        c: root.c; quiet: true; large: true
        glyph: "chevron-left"; label: root.places.under
        maxWidth: Math.max(80, root.width - root.indent * 2 - 40)
        tip: "Back"; keys: "h"; tipAlign: "left"
        onClicked: root.win.back()
    }
    AppHeaderButton {
        visible: !root.list && !root.sidebarShown
        anchors.right: parent.right; anchors.rightMargin: root.indent
        y: 14
        c: root.c; glyph: "panel-left"; tip: "Sidebar"; keys: "Tab"; tipAlign: "right"
        onClicked: root.sidebarAsked()
    }
}
