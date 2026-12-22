import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar: New, Read later and Saved, the feeds under their heading (its + adds one), the library's Books and Magazines under
// theirs; at the foot a note while it fetches or has something to say. Fetch now sits at the name's right, shown while the
// pointer is on its line (as the other apps' Settings gear) and, turning, while it fetches (#5563). Of the feeds it shows eight at most,
// those with new stories first (FeedOrder.js, #5457), and More opens the Feeds page with them all: tens of feed rows
// pushed the library out of sight. The picked feed stays in sight even when it isn't among the eight.
// The keys come here with ← h from the page's left edge (#5664): j k open the row above or below at once, → l go back
// to the page, as in Tasks.
AppSidebar {
    id: root
    required property var app               // the window: sources, source, pickSource(), feedMenu(), store
    property bool gPending: false

    // The row at i of those shown (the nearest, past either end), its page beside the sidebar at once; the keys stay here
    function pickAt(i) {
        const row = app.sideOrder[Math.max(0, Math.min(app.sideOrder.length - 1, i))]
        if (row !== (app.feedsPage ? "more" : app.source)) app.pickRow(row)
        forceActiveFocus()
    }
    Keys.onPressed: e => key(e)
    // The window's IPC key hands a test's here too
    function key(e) {
        const k = e.key
        const at = app.sideOrder.indexOf(app.feedsPage ? "more" : app.source)
        const gg = gPending && e.text === "g"
        gPending = false
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) {
            // Ctrl ↑ ↓ as ↑ ↓: the window's own would take the keys to the page
            if (k === Qt.Key_Down || k === Qt.Key_Up) pickAt(at + (k === Qt.Key_Down ? 1 : -1))
            else if (k === Qt.Key_Backspace) { if (!app.feedsPage && !e.isAutoRepeat) app.askRemove(app.source) }
            else { app.windowKey(e); return }
            e.accepted = true
            return
        }
        app.look.moved(e)
        if (k === Qt.Key_Escape && app.sheetShown) app.toggleSheet()    // the key sheet over the window first
        else if (k === Qt.Key_Down || k === Qt.Key_J) pickAt(at + 1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) pickAt(at - 1)
        else if (k === Qt.Key_Home || gg) pickAt(0)
        else if (e.text === "g") gPending = true
        else if (k === Qt.Key_End || e.text === "G") pickAt(app.sideOrder.length - 1)
        else if (k >= Qt.Key_1 && k <= Qt.Key_9) { if (k - Qt.Key_1 < app.sideOrder.length) pickAt(k - Qt.Key_1) }
        else if (k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_O || k === Qt.Key_Return || k === Qt.Key_Enter
                 || k === Qt.Key_Escape || k === Qt.Key_Tab || k === Qt.Key_Backtab) app.refocus()
        // The feed picked; on More the source below it isn't what shows
        else if ((k === Qt.Key_R || k === Qt.Key_F2) && !app.feedsPage) app.askRename(app.source)
        else if ((k === Qt.Key_D || k === Qt.Key_Delete) && !app.feedsPage) app.askRemove(app.source)
        else { app.windowKey(e); return }
        e.accepted = true
    }
    title: "Reader"
    // The name and the rows where Tasks has them (#5443), as Notes, Files and Deck: the name 19 px, the rows as at 17
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
    bottomMargin: 18

    titleItems: [
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.titleHovered || root.app.store.fetching
            implicitWidth: 22
            c: root.c
            glyph: "refresh-cw"; glyphColor: root.c.faint
            spinning: root.app.store.fetching
            tip: "Fetch now"; keys: "⌘R"; tipAlign: "right"
            onClicked: root.app.refresh()
        }
    ]

    readonly property var sources: app.sources
    function rowsOf(kinds) { return sources.map((s, i) => Object.assign({ index: i }, s)).filter(s => kinds.indexOf(s.kind) >= 0) }

    component Row: AppNavRow {
        id: navRow
        required property var modelData
        c: root.c
        active: root.activeFocus
        glyph: modelData.glyph
        label: modelData.name
        count: String(modelData.count || "")
        countColor: modelData.error ? root.c.danger : root.c.faint
        selected: modelData.index === root.app.source && !root.app.feedsPage
        onClicked: root.app.pickSource(modelData.index)
        // A feed's menu: Rename, Remove (FeedMenu.qml)
        TapHandler {
            acceptedButtons: Qt.RightButton
            enabled: navRow.modelData.kind === "feed"
            onTapped: p => root.app.feedMenu(navRow.modelData.index, navRow, p.position)
        }
    }

    Repeater { model: root.rowsOf(["new", "later", "saved"]); delegate: Row {} }
    // The headings with the kit's own room over them, as Tasks' Projects (#5443)
    AppNavSection {
        c: root.c
        text: "Feeds"
        glyph: "plus"; tip: "Add a feed"; keys: "n  ⌘V"
        onClicked: root.app.addFeed()
    }
    Repeater {
        model: root.app.sideFeeds.ids.map(id => root.sources.findIndex(s => s.key === id)).filter(i => i >= 0)
                   .map(i => Object.assign({ index: i }, root.sources[i]))
        delegate: Row {}
    }
    // Every feed, on a page of their own (FeedsPage.qml); its count, how many the rows above leave out
    AppNavRow {
        visible: root.app.store.feeds.length > 0
        c: root.c
        active: root.activeFocus
        glyph: "ellipsis"
        label: "More"
        count: root.app.sideFeeds.left ? String(root.app.sideFeeds.left) : ""
        countColor: root.c.faint
        selected: root.app.feedsPage
        onClicked: root.app.openFeeds()
    }
    AppNavSection {
        visible: root.rowsOf(["books", "magazines"]).length > 0
        c: root.c
        text: "Library"
    }
    Repeater { model: root.rowsOf(["books", "magazines"]); delegate: Row {} }
    Item { Layout.fillHeight: true }

    // Fetching, or a note (Saved, Removed): when they were last fetched said little (Jari, #5395)
    Text {
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: 28; Layout.rightMargin: 16
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: root.app.note !== "" ? root.app.note
            : root.app.store.fetching ? "Fetching…" : ""
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
}
