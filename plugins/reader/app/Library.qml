import QtQuick
import Quickshell
import qs
import qs.kit

// The shelf: the books or the magazines of the library's folder as covers in rows, the ones being read first (with how
// far), then the rest, newest first. ⏎ or a click opens one where it was left (BookView.qml, PdfView.qml).
FocusScope {
    id: shelf
    required property QtObject c
    required property QtObject t
    required property var app
    property string title: "Books"
    property string kind: "book"            // book | magazine
    property var books: []                  // the library's of this kind, in the shelf's order
    property string dir: ""
    property bool loaded: false
    property int current: 0
    signal open(var book)

    readonly property real coverH: Math.round(Math.max(190, Math.min(300, height * 0.3)))
    readonly property real coverW: Math.round(coverH * (kind === "magazine" ? 0.72 : 0.66))
    readonly property int sideMargin: width >= 880 ? 40 : 24

    function step(d) { current = Math.max(0, Math.min(books.length - 1, current + d)); grid.positionViewAtIndex(current, GridView.Contain) }
    function row(d) { step(d * Math.max(1, Math.floor(grid.width / grid.cellWidth))) }

    // The kit's page header, as the front page's: the shelf's name, and how many and where under it
    AppPageHeader {
        id: header
        width: shelf.width
        indent: shelf.sideMargin
        c: shelf.c
        title: shelf.title
        subtitle: (shelf.books.length ? shelf.books.length + (shelf.kind === "magazine" ? " magazine" : " book") + (shelf.books.length === 1 ? "" : "s") + "  ·  " : "")
                  + shelf.dir.replace(Quickshell.env("HOME"), "~")
    }
    Rectangle { x: shelf.sideMargin; y: header.height + 18; width: shelf.width - 2 * shelf.sideMargin; height: 1; color: c.divider }

    GridView {
        id: grid
        x: shelf.sideMargin - 12
        y: header.height + 36
        width: shelf.width - 2 * shelf.sideMargin + 24
        height: shelf.height - y
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        cellWidth: shelf.coverW + 44
        cellHeight: shelf.coverH + 112
        model: shelf.books
        currentIndex: shelf.current
        delegate: Item {
            id: cell
            required property var modelData
            required property int index
            width: grid.cellWidth; height: grid.cellHeight
            readonly property var book: modelData
            readonly property real done: book.progress || 0
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { shelf.current = cell.index; shelf.open(cell.book) } }

            BookCover {
                id: cover
                x: 12; y: 6
                width: shelf.coverW; height: shelf.coverH
                c: shelf.c; t: shelf.t
                book: cell.book
                current: cell.index === shelf.current && shelf.activeFocus && c.keyboard
                scale: hover.hovered ? 1.02 : 1
                Behavior on scale { NumberAnimation { duration: 120 } }
            }
            // How far: a line under the cover, for one begun
            AppProgress {
                x: cover.x; y: cover.y + cover.height + 10
                width: cover.width
                visible: cell.done > 0.005
                c: shelf.c
                value: cell.done
            }
            Column {
                x: cover.x; y: cover.y + cover.height + 20
                width: cover.width
                spacing: 3
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    text: cell.book.title || ""
                    font.family: c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
                    lineHeight: 1.1
                    color: c.title
                }
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    text: cell.book.error ? "Didn't open: " + cell.book.error
                        : [cell.book.author || (cell.book.pages ? cell.book.pages + " pages" : ""),
                           cell.done >= 0.995 ? "read" : cell.done > 0.005 ? Math.round(cell.done * 100) + " %" : ""].filter(x => x).join("  ·  ")
                    font.family: c.font; font.pixelSize: Theme.size.small
                    color: cell.book.error ? c.danger : c.dim
                }
            }
        }
    }

    AppEmpty {
        visible: shelf.loaded && shelf.books.length === 0
        anchors.centerIn: grid
        c: shelf.c
        room: grid.width
        title: shelf.kind === "magazine" ? "No magazines yet" : "No books yet"
        text: (shelf.kind === "magazine" ? "Magazines are the PDFs of a magazine's size in " : "Put EPUB and PDF files in ")
              + shelf.dir.replace(Quickshell.env("HOME"), "~") + "."
    }

    Keys.onPressed: e => {
        const k = e.key
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
        shelf.app.look.moved(e)
        if (k === Qt.Key_Right || k === Qt.Key_Space) step(1)
        // ← from the first book, and h, to the sidebar; a held ← stops at the first book
        else if (k === Qt.Key_H || (k === Qt.Key_Left && current === 0)) { if (!e.isAutoRepeat) shelf.app.toSide() }
        else if (k === Qt.Key_Left) step(-1)
        else if (k === Qt.Key_Down || k === Qt.Key_J) row(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) row(-1)
        else if (k === Qt.Key_Home) step(-books.length)
        else if (k === Qt.Key_End) step(books.length)
        else if ((k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_L || k === Qt.Key_O) && books[current]) open(books[current])
        else { shelf.app.windowKey(e); return }
        e.accepted = true
    }
}
