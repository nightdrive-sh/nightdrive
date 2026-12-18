import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar: New and Saved, the feeds under their heading (its + adds one), the library's Books and Magazines under
// theirs; at the foot how the feeds are (fetching, when last fetched, a note), Fetch now and the feeds' settings.
AppSidebar {
    id: root
    required property var app               // the window: sources, source, pickSource(), store
    title: "Reader"
    headerHeight: 74
    contentTop: 92
    bottomMargin: 18

    readonly property var sources: app.sources
    function rowsOf(kinds) { return sources.map((s, i) => Object.assign({ index: i }, s)).filter(s => kinds.indexOf(s.kind) >= 0) }

    component Row: AppNavRow {
        required property var modelData
        c: root.c
        glyph: modelData.glyph
        label: modelData.name
        count: String(modelData.count || "")
        countColor: modelData.error ? root.c.danger : root.c.faint
        selected: modelData.index === root.app.source
        onClicked: root.app.pickSource(modelData.index)
    }

    Repeater { model: root.rowsOf(["new", "saved"]); delegate: Row {} }
    AppNavSection {
        Layout.topMargin: 14
        c: root.c
        text: "Feeds"
        glyph: "plus"; tip: "Add a feed"; keys: "n  ⌘V"
        onClicked: root.app.addFeed()
    }
    Repeater { model: root.rowsOf(["feed"]); delegate: Row {} }
    AppNavSection {
        Layout.topMargin: 14
        visible: root.rowsOf(["books", "magazines"]).length > 0
        c: root.c
        text: "Library"
    }
    Repeater { model: root.rowsOf(["books", "magazines"]); delegate: Row {} }
    Item { Layout.fillHeight: true }

    // How the feeds are: fetching, when they were last fetched, or what went wrong
    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 28; Layout.rightMargin: 16
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: root.app.note !== "" ? root.app.note
            : root.app.store.fetching ? "Fetching…"
            : root.app.store.lastFetch ? "Fetched at " + Qt.formatTime(new Date(root.app.store.lastFetch), "hh:mm") : ""
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    RowLayout {
        Layout.leftMargin: 22; Layout.topMargin: 6
        spacing: 2
        AppIconButton { c: root.c; glyph: "refresh-cw"; tip: "Fetch now"; keys: "⌘R"; tipSide: "above"; onClicked: root.app.refresh() }
        AppIconButton { c: root.c; glyph: "settings-2"; tip: "Feeds"; keys: "⌘,"; tipSide: "above"; onClicked: root.app.openFeeds() }
    }
}
