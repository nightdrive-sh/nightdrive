import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: the places looked up last, each a row that goes there. Favourites come over them with #5932.
AppSidebar {
    id: root
    required property QtObject lookup
    signal picked(int index)            // by a click; the keys' pick comes through AppKeys
    signal removed(int index)
    signal cleared()
    title: "Maps"
    headed: true

    AppNavSection { c: root.c; text: "Recents" }
    Repeater {
        model: root.lookup.recents
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph || "map-pin"; label: modelData.name
            selected: root.lookup.index === index
            active: root.activeFocus
            onClicked: root.picked(index)
            AppRightTap { onTapped: point => menu.openFor(row.index, point.scenePosition) }
        }
    }
    AppEmpty {
        visible: !root.lookup.recents.length
        c: root.c
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 6
        room: root.width - 40
        size: Theme.size.small
        title: "Nothing looked up yet."
        text: "Search with /, or click a place on the map."
    }
    Item { Layout.fillHeight: true }

    AppMenu {
        id: menu
        property int row: -1
        c: root.c
        search: false; menuWidth: 220
        function openFor(i, at) {
            row = i
            openAt(root, root.mapFromItem(null, at.x, at.y), [{ text: "Remove from Recents", glyph: "x", keys: "d", act: "remove" },
                                                              { text: "Clear Recents", glyph: "trash-2", act: "clear" }])
        }
        onPicked: item => { if (item.act === "clear") root.cleared(); else root.removed(row) }
    }
}
