import QtQuick
import qs
import "Page.js" as Page

// A section of a page (#5068): its name, which folds it (one that is `closed` starts so), and its blocks, as rows or as
// cards, two abreast even on a page 320 px wide. The cards stand on columns of the whole width (#5098, Page.widths), one
// as wide as several (a block's `width`, #5088) taking as many of them. A group opened among cards takes a line of its own,
// as does a block whose own look (#5099) is a row; one whose look is a tile is a card among rows too.
Column {
    id: root
    required property Item page          // RoomPage
    required property var section
    required property bool first
    readonly property string key: Page.sectionKey(section)
    readonly property bool headed: Page.headed(section)
    readonly property bool open: Page.isOpen(page.open, key, section)
    readonly property bool cards: section.view === "cards"
    // Any block drawn as a tile, by the section's view or its own look (#5099): its blocks stand on the cards' columns
    readonly property bool tiles: section.blocks.some(b => tile(b))
    function tile(b) { return Page.look(page.store.types, section, b) === "tile" }
    readonly property QtObject c: page.c
    readonly property Item face: heading
    readonly property int gap: 8
    // Every block's edge lines up with the page's name and the sections' names (#5097), a card's and a row's alike, its
    // ground plain, picked or a long slider's: a row's alone went out past them by its padding (#5100). Only a section's
    // heading, which is no block, keeps the width. On a page 320 px wide the cards need the room
    readonly property int inset: width >= 340 ? c.rowPad : 0
    readonly property real lineWidth: width - 2 * inset
    readonly property int cardMin: 172
    readonly property int columns: Math.max(lineWidth >= 280 ? 2 : 1, Math.floor((lineWidth + gap) / (cardMin + gap)))
    readonly property var widths: !tiles || !open ? [] : Page.widths(Array.from(section.blocks, b => !tile(b) ||
        b.type === "lights" && Page.known(page.store.types, b) && Page.isOpen(page.open, b.id) ? columns : Page.span(b, columns)), columns, Math.floor(lineWidth), gap)
    topPadding: first ? 0 : headed ? 14 : 10
    // The heading's ground, when it is picked, stands off the blocks as they do from each other (#5087)
    // and the cards' gap is the whole page's once it has a tile anywhere (#5126), as its rows have the cards' ground
    readonly property int blockGap: page.tiled ? gap : 2
    spacing: blockGap

    BlockHeading {
        id: heading
        visible: root.headed
        height: visible ? implicitHeight : 0
        width: root.width
        c: root.c
        title: root.section.title || (root.section.blocks.length ? "More" : "New section")
        count: root.open || !root.section.blocks.length ? "" : String(root.section.blocks.length)
        open: root.open
        selected: root.page.active && root.page.key === root.key      // as a block's (Block.qml)
        active: root.page.active && selected
        onClicked: root.page.picked(root.key)
        onPressed: root.page.toggleOpen(root.key)
        onMenuAsked: at => root.page.menuAsked(at)
    }
    Text {
        visible: root.open && !root.section.blocks.length
        leftPadding: root.c.rowPad; topPadding: 6; bottomPadding: 6
        textFormat: Text.PlainText
        text: "Nothing here yet: n adds something"
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Flow {
        visible: root.open
        x: root.inset
        width: root.lineWidth
        spacing: root.blockGap
        Repeater {
            model: root.open ? root.section.blocks : []
            delegate: Block {
                required property var modelData
                required property int index
                page: root.page
                block: modelData
                card: root.tile(modelData)
                // A row on a page with cards has their ground, whichever section it is in, and so has a long slider anywhere: a bar of its own, not a list's row
                grounded: !card && (root.page.tiled || modelData.look === "slider")
                width: root.widths[index] || root.lineWidth      // none: a row (a row's look among cards: a line of its own)
            }
        }
    }
    Component.onCompleted: page.placed[key] = root
    Component.onDestruction: if (page.placed[key] === root) delete page.placed[key]
}
