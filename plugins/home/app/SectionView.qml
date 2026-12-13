import QtQuick
import qs
import "Page.js" as Page

// A section of a page (#5068): its name, which folds it (one that is `closed` starts so), and its blocks, as rows or as
// cards that fill the width, two abreast even on a page 320 px wide. A card may be as wide as several
// (a block's `width`, #5088), and goes to the next line when it doesn't fit on this one. A group opened among cards takes
// a line of its own.
Column {
    id: root
    required property Item page          // RoomPage
    required property var section
    required property bool first
    readonly property string key: Page.sectionKey(section)
    readonly property bool headed: Page.headed(section)
    readonly property bool open: Page.isOpen(page.open, key, section)
    readonly property bool cards: section.view === "cards"
    readonly property QtObject c: page.c
    readonly property Item face: heading
    readonly property int gap: 8
    readonly property int cardMin: 172
    readonly property int columns: Math.max(width >= 280 ? 2 : 1, Math.floor((width + gap) / (cardMin + gap)))
    readonly property real cardWidth: Math.floor((width - (columns - 1) * gap) / columns)
    function wide(b) { const n = Page.span(b, columns); return n * cardWidth + (n - 1) * gap }
    topPadding: first ? 0 : headed ? 14 : 10
    // The heading's ground, when it is picked, stands off the blocks as they do from each other (#5087)
    readonly property int blockGap: cards ? gap : 2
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
        selected: root.page.key === root.key
        active: root.page.active && selected
        onClicked: root.page.picked(root.key)
        onPressed: root.page.toggleOpen(root.key)
        onMenuAsked: root.page.menuAsked()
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
        width: root.width
        spacing: root.blockGap
        Repeater {
            model: root.open ? root.section.blocks : []
            delegate: Block {
                required property var modelData
                page: root.page
                block: modelData
                card: root.cards
                width: root.cards && !open ? root.wide(modelData) : root.width
            }
        }
    }
    Component.onCompleted: page.placed[key] = root
    Component.onDestruction: if (page.placed[key] === root) delete page.placed[key]
}
