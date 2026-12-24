import QtQuick
import qs
import "Flow.js" as Flow

// An article in one column scrolled down, for the pane beside the list (ArticleView's preview, #5408): a narrow pane
// turned a page at a time showed a page bar under a column that seldom filled one. The same opening (hero) and type
// as the pages (BlockText, Flow.js), without the drop cap. The wheel, the touchpad and the keys (ArticleView) scroll it.
Flickable {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    property var story: null                // the article's, for its text's Copy Link (SelectArea); a book has none
    property var blocks: []
    property Component hero: null

    readonly property int sideMargin: width >= 1000 ? 64 : 32
    readonly property real colW: Math.floor(Math.min(width - 2 * sideMargin, 680))
    readonly property real colX: Math.round((width - colW) / 2)
    readonly property int unit: t.bodyLine
    // The pages' height for the opening's picture (ArticleHero takes a share of it)
    readonly property real pageH: height

    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentWidth: width
    contentHeight: body.y + body.height + 3 * unit
    TouchScroll { view: view }

    // ↓ j a line or two, Space and PgDn a screen less a few lines, so the line read last stays in sight
    // Only the keys' steps glide: the touchpad's TouchScroll sets contentY itself, and an animation under it would lag
    // its fingers and stop its glide. A step taken during the last one goes on from where that one was going
    function scroll(dy) {
        const from = keyGlide.running ? keyGlide.to : contentY
        keyGlide.stop()
        keyGlide.from = contentY
        keyGlide.to = Math.max(0, Math.min(Math.max(0, contentHeight - height), from + dy))
        keyGlide.start()
    }
    NumberAnimation { id: keyGlide; target: view; property: "contentY"; duration: 140; easing.type: Easing.OutCubic }
    function lines(d) { scroll(d * unit * 2) }
    function screens(d) { scroll(d * Math.max(unit, height - 3 * unit)) }
    function toTop() { keyGlide.stop(); contentY = 0 }
    function toEnd() { scroll(contentHeight) }

    // The block at the top and how far past its own top, for the next start (ArticleView.place); null at the text's top
    function anchor() {
        if (contentY <= 0) return null
        const y = contentY - body.y, block = y > 0 ? body.childAt(body.width / 2, y) : null
        return { b: block ? block.index : 0, dy: Math.round(block ? y - block.y : y) }
    }
    function toAnchor(at) {
        body.forceLayout()
        const block = blockItems.itemAt(at.b)
        keyGlide.stop()
        contentY = Math.max(0, Math.min(body.y + (block ? block.y : 0) + at.dy, contentHeight - height))
    }

    // The mouse selects the text, from the headline on (#5411); a drag held at the top or the bottom scrolls on
    readonly property TextSelect sel: TextSelect { app: view.app }
    onBlocksChanged: sel.deselect()
    readonly property alias selectArea: area
    SelectArea {
        id: area
        z: 1
        width: view.contentWidth; height: view.contentHeight
        sel: view.sel; c: view.c; app: view.app
        story: view.story
        flick: view
    }

    Loader {
        id: opening
        x: view.colX
        width: view.colW
        sourceComponent: view.hero
    }
    Column {
        id: body
        x: view.colX
        y: opening.height
        width: view.colW
        Repeater {
            id: blockItems
            model: view.blocks
            delegate: Item {
                id: block
                required property var modelData
                required property int index
                readonly property bool image: modelData.t === "img"
                readonly property real gap: Flow.before(view.blocks, index, view.unit)
                width: body.width
                // A heading as tall as the pages make it (Flow.headH), so the same space comes under it
                height: gap + (image ? pic.height + (caption.visible ? 8 + caption.height : 0) + view.unit / 2
                               : modelData.t === "h" ? Flow.headH(words.height, view.unit) : words.height)

                Image {
                    id: pic
                    visible: block.image
                    y: block.gap
                    x: Math.round((parent.width - width) / 2)
                    // As wide as the column, no taller than most of the pane: a tall picture shouldn't fill it alone
                    width: block.image ? Math.min(parent.width, view.height * 0.7 * (block.modelData.iw || 4) / (block.modelData.ih || 3)) : 0
                    height: block.image ? width * (block.modelData.ih || 3) / (block.modelData.iw || 4) : 0
                    source: block.image && block.modelData.path ? "file://" + block.modelData.path : ""
                    sourceSize.width: Math.min(1800, Math.round(width * 1.5))
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                }
                Text {
                    id: caption
                    visible: block.image && text !== ""
                    y: pic.y + pic.height + 8
                    width: parent.width
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    lineHeightMode: Text.FixedHeight
                    lineHeight: view.t.captionLine
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    text: block.image ? block.modelData.cap || "" : ""
                    font.family: view.c.font; font.pixelSize: view.t.caption
                    color: view.c.dim
                }
                // A quote's rule in the theme's colour, down its lines
                Rectangle {
                    visible: block.modelData.t === "q"
                    x: 2; y: block.gap; width: 2; height: words.height
                    color: view.c.primary
                }
                // A list item's mark on its first line
                Text {
                    visible: block.modelData.t === "li"
                    x: 6; y: block.gap
                    height: view.t.bodyLine
                    verticalAlignment: Text.AlignVCenter
                    text: block.modelData.n || "•"
                    font.family: view.t.text; font.pixelSize: view.t.body
                    color: view.c.primary
                }
                BlockText {
                    id: words
                    visible: !block.image
                    // A heading lower in its place, as on the pages (Flow.headDrop)
                    y: block.gap + (block.modelData.t === "h" ? Flow.headDrop(view.unit) : 0)
                    width: parent.width
                    height: block.image ? 0 : implicitHeight
                    block: block.image ? null : block.modelData
                    t: view.t; c: view.c
                    indent: Flow.indented(view.blocks, block.index, -1)
                    sel: block.image ? null : view.sel
                    key: block.index
                }
            }
        }
    }
}
