import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar: New episodes, Up Next, Search and For you, then the podcasts subscribed to with their covers. `rows` is what the
// keys go by.
AppSidebar {
    id: root
    required property var store
    required property var covers
    property string view: ""                // the page that shows: new, queue, search, foryou or podcast
    property string podcast: ""             // and whose, on a podcast's
    signal picked(int i)
    signal menuAsked(var podcast, Item item, point at)
    title: "Podcasts"
    titleY: c.logoTop
    contentTop: c.rowsTop
    readonly property var pages: [
        { view: "new", label: "New episodes", glyph: "podcast", count: store.fresh.length },
        { view: "queue", label: "Up Next", glyph: "list-music", count: store.queue.length },
        { view: "search", label: "Search", glyph: "search", count: 0 },
        { view: "foryou", label: "For you", glyph: "sparkles", count: 0 }]
    readonly property var rows: pages.concat(store.podcasts.map(p => ({ view: "podcast", podcast: p })))
    readonly property int index: rows.findIndex(r => r.view === view && (view !== "podcast" || r.podcast.id === podcast))

    Repeater {
        model: root.pages
        delegate: AppNavRow {
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph; label: modelData.label
            count: modelData.count ? String(modelData.count) : ""
            selected: root.index === index
            active: root.activeFocus
            onClicked: root.picked(index)
        }
    }
    AppNavSection { visible: root.store.podcasts.length > 0; c: root.c; text: "Podcasts" }
    Repeater {
        model: root.store.podcasts
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            // The cover sits over the glyph, a little larger than it
            glyph: "podcast"
            glyphColor: "transparent"
            label: modelData.title
            count: modelData.error ? "" : String(root.store.counts[modelData.id] || "")
            countGlyph: modelData.error ? "triangle-alert" : ""
            countColor: modelData.error ? root.c.warning : root.c.faint
            selected: root.index === index + root.pages.length
            active: root.activeFocus
            onClicked: root.picked(index + root.pages.length)
            AppRightTap { onTapped: p => root.menuAsked(row.modelData, row, p.position) }
            Cover {
                x: 9; anchors.verticalCenter: parent.verticalCenter
                c: root.c; covers: root.covers; url: row.modelData.image; size: 22
            }
        }
    }
    Item { Layout.fillHeight: true }
}
