import QtQuick
import qs
import "Flow.js" as Flow

// One page of text (Pages.qml's): on the first, the opening; then each column's pieces where Paginate.js put them.
// A piece of a paragraph is the whole paragraph set again, clipped to its lines.
Item {
    id: pg
    required property var view
    required property int index
    readonly property var page: view.pages[index] || { cols: [] }

    // The article's picture at its left (Pages.qml's beside)
    Loader {
        active: pg.index === 0 && view.beside
        x: view.spreadX; y: 0
        width: view.colW
        sourceComponent: view.picture
    }
    // The opening (an article's headline, a chapter's name), the view's own
    Loader {
        active: pg.index === 0 && !!view.hero
        x: view.spreadX + view.heroX; y: 0
        width: view.spreadW - view.heroX
        sourceComponent: view.hero
    }

    Repeater {
        model: pg.page.cols.length
        delegate: Item {
            id: col
            required property int index
            x: view.spreadX + (pg.index === 0 ? view.heroX : 0) + index * (view.colW + view.colGap)
            y: pg.index === 0 ? view.heroH : 0
            width: view.colW
            height: view.pageH - y
            Repeater {
                model: pg.page.cols[col.index]
                delegate: Item {
                    id: piece
                    required property var modelData
                    readonly property var block: view.blocks[modelData.b] || ({ t: "p", h: "" })
                    readonly property bool image: block.t === "img"
                    // A heading sits lower in its place, nearer the text it opens (Flow.headDrop)
                    y: modelData.y + (block.t === "h" ? Flow.headDrop(view.unit) : 0)
                    width: col.width
                    height: modelData.h

                    // A picture: as wide as the column, its caption under it
                    Image {
                        id: img
                        visible: piece.image
                        x: Math.round((parent.width - width) / 2)
                        width: Math.min(parent.width, piece.image ? (parent.height - caption.height - (caption.visible ? 8 : 0)) * (piece.block.iw || 1) / (piece.block.ih || 1) : 0)
                        height: piece.image ? width * (piece.block.ih || 1) / (piece.block.iw || 1) : 0
                        source: piece.image && piece.block.path ? "file://" + piece.block.path : ""
                        sourceSize.width: Math.min(1800, Math.round(width * 1.5))
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Text {
                        id: caption
                        visible: piece.image && text !== ""
                        y: img.height + 8
                        width: parent.width
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        lineHeightMode: Text.FixedHeight
                        lineHeight: view.t.captionLine
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        text: piece.image ? piece.block.cap || "" : ""
                        font.family: view.c.font; font.pixelSize: view.t.caption
                        color: view.c.dim
                    }

                    // A quote's rule in the theme's colour, down its lines
                    Rectangle {
                        visible: piece.block.t === "q"
                        x: 2; width: 2; height: parent.height
                        color: view.c.primary
                    }
                    // A list item's mark on its first line
                    Text {
                        visible: piece.block.t === "li" && piece.modelData.start === 0
                        x: 6
                        height: view.t.bodyLine
                        verticalAlignment: Text.AlignVCenter
                        text: piece.block.n || "•"
                        font.family: view.t.text; font.pixelSize: view.t.body
                        color: view.c.primary
                    }
                    // The paragraph set whole, clipped to this piece's lines; the clip is what the selection's
                    // pointer finds it by (TextSelect.qml)
                    Item {
                        id: lines
                        visible: !piece.image
                        width: parent.width; height: parent.height
                        clip: true
                        BlockText {
                            id: words
                            y: -piece.modelData.start * lineH
                            width: parent.width
                            block: piece.image ? null : piece.block
                            t: view.t; c: view.c
                            dropCap: piece.modelData.b === view.capBlock
                            indent: view.indented(piece.modelData.b)
                            capWidth: view.capWidth
                            capRoom: view.capRoom(piece.modelData.b)
                            sel: piece.image ? null : view.sel
                            key: piece.modelData.b
                            hit: lines
                        }
                    }
                    // The drop cap: the paragraph's first letter, from the first line's capitals down to the third
                    // line's baseline
                    DropCap {
                        visible: piece.modelData.b === view.capBlock && piece.modelData.start === 0
                        t: view.t
                        paragraph: words
                        letter: piece.block.h ? piece.block.h.charAt(0) : ""
                        color: view.c.title
                    }
                }
            }
        }
    }
}
