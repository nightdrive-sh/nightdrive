import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: Search, Favourites and Recents, and under them what the picked one holds. None has anything yet: the
// search comes with #5931, favourites and recents with #5932, and each then puts its rows in place of the words here.
AppSidebar {
    id: root
    property int page: 0
    signal pagePicked(int index)
    title: "Maps"

    readonly property var pages: [
        { label: "Search", glyph: "search", title: "No search yet.", text: "Soon you find an address or a place here as you type." },
        { label: "Favourites", glyph: "star", title: "No favourites yet.", text: "The places you save will be here." },
        { label: "Recents", glyph: "history", title: "Nothing recent yet.", text: "The places you looked up last will be here." }
    ]

    Repeater {
        model: root.pages
        delegate: AppNavRow {
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph; label: modelData.label
            selected: root.page === index
            active: root.activeFocus
            onClicked: root.pagePicked(index)
        }
    }
    AppEmpty {
        c: root.c
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 36
        Layout.preferredWidth: root.width - 40
        room: root.width - 40
        size: Theme.size.body
        title: root.pages[root.page].title
        text: root.pages[root.page].text
    }
    Item { Layout.fillHeight: true }
}
