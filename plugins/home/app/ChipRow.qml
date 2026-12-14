import QtQuick
import "Chips.js" as Chips
import "Page.js" as Page

// The row of chips under a page's title (#5128), centred on the page in as many lines as it needs (a Flow keeps its last
// line at the left). Without chips it takes no room at all.
Item {
    id: root
    required property Item page          // RoomPage
    readonly property var chips: Page.chips(page.room)
    readonly property int gap: 8
    readonly property int line: 30       // a chip's height
    visible: chips.length > 0
    height: spots.length ? spots[spots.length - 1].y + line + 16 : 0

    property int made: 0                 // itemAt tells no binding when its item comes
    readonly property var spots: {
        made
        const widths = []
        for (let i = 0; i < each.count; i++) { const it = each.itemAt(i); if (it) widths.push(it.implicitWidth) }
        return Chips.lines(widths, width, line, gap)
    }
    Repeater {
        id: each
        model: root.chips
        onItemAdded: root.made++
        onItemRemoved: root.made++
        delegate: Chip {
            required property var modelData
            required property int index
            page: root.page
            chip: modelData
            most: Math.min(320, root.width)
            x: root.spots[index] ? root.spots[index].x : 0
            y: root.spots[index] ? root.spots[index].y : 0
        }
    }
    // The row as Carry.js takes a section: cards on one line, so the mark is beside a chip. ground: the page's column
    function laidOut(ground) {
        const box = i => { const o = i.mapToItem(ground, 0, 0); return { x: o.x, y: o.y, width: i.width, height: i.height } }
        return [{ id: "", rect: box(root), head: null, open: true, cards: true, wide: Infinity, gap: gap, count: chips.length,
                  blocks: chips.map(c => page.placed[Page.chipKey(c)] ? { id: Page.chipKey(c), rect: box(page.placed[Page.chipKey(c)]) } : null).filter(b => b) }]
    }
}
