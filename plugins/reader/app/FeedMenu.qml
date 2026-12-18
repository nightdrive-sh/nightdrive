import QtQuick
import qs.kit

// A feed's menu, on a right click on its row in the sidebar (#5409): Rename and Remove, as r (F2) and d do. The kit's
// AppMenu at the pointer, as StoryMenu's; Remove apart, under a line, as it takes the feed away (after asking).
Item {
    id: root
    required property QtObject c
    required property var app               // the window: askRename(), askRemove()
    property int source: -1                 // the feed's row among the window's sources

    // item: the row clicked; pos: the pointer in it
    function openFor(i, item, pos) {
        source = i
        // As StoryMenu: a spot of no height 24 px left of the pointer puts the menu's corner at the pointer
        const at = item.mapToItem(root, pos.x, pos.y)
        spot.x = at.x - 24
        spot.y = at.y
        menu.open(spot, [
            { act: "rename", text: "Rename…", glyph: "pencil", keys: "r" },
            { act: "remove", text: "Remove…", glyph: "trash-2", keys: "d", line: true }
        ])
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 240
        onPicked: item => {
            if (item.act === "rename") root.app.askRename(root.source)
            else root.app.askRemove(root.source)
        }
    }
}
