import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar: New, Read later and Saved, the feeds under their heading (its + adds one), the library's Books and Magazines under
// theirs; at the foot a note while it fetches or has something to say, Fetch now and the feeds' settings.
AppSidebar {
    id: root
    required property var app               // the window: sources, source, pickSource(), feedMenu(), store
    title: "Reader"
    headerHeight: 74
    contentTop: 92
    bottomMargin: 18

    readonly property var sources: app.sources
    function rowsOf(kinds) { return sources.map((s, i) => Object.assign({ index: i }, s)).filter(s => kinds.indexOf(s.kind) >= 0) }

    component Row: AppNavRow {
        id: navRow
        required property var modelData
        c: root.c
        glyph: modelData.glyph
        label: modelData.name
        count: String(modelData.count || "")
        countColor: modelData.error ? root.c.danger : root.c.faint
        selected: modelData.index === root.app.source
        onClicked: root.app.pickSource(modelData.index)
        // A feed's menu: Rename, Remove (FeedMenu.qml)
        TapHandler {
            acceptedButtons: Qt.RightButton
            enabled: navRow.modelData.kind === "feed"
            onTapped: p => root.app.feedMenu(navRow.modelData.index, navRow, p.position)
        }
    }

    Repeater { model: root.rowsOf(["new", "later", "saved"]); delegate: Row {} }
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
    RowLayout {
        Layout.leftMargin: 22; Layout.topMargin: 6
        spacing: 2
        AppIconButton { c: root.c; glyph: "refresh-cw"; tip: "Fetch now"; keys: "⌘R"; tipSide: "above"; onClicked: root.app.refresh() }
        AppIconButton { c: root.c; glyph: "settings-2"; tip: "Feeds"; keys: "⌘,"; tipSide: "above"; onClicked: root.app.openFeeds() }
    }
}
