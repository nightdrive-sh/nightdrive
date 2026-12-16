import QtQuick
import qs
import "Markdown.js" as Markdown
import "MarkdownTable.js" as Table

// Tables in the Markdown editor's text (#5263, MarkdownEditor.qml): a pipe table ("| a | b |", "|---|---|") drawn as a
// table, its header in the titles' colour, its cells in the text's font with their bold, code and links, as Notes'
// reading view drew it (MarkdownTable.js). Its Markdown stays the text: LiveMarkdown.js leaves a see-through room in the
// field as big as the table (size()), and the table is a Text over that room, scrolling with it. With the cursor in it
// (a click on it, the arrow keys) the table is its Markdown again, to be written in, and drawn once the cursor leaves.
//
// A table wider than the text wraps its cells at their spaces, as Qt lays it out; one that still won't fit (a long
// address, code) wraps them anywhere, so nothing is cut at the text's edge.
Item {
    id: root
    required property QtObject c
    required property QtObject doc              // MarkdownDoc
    signal linkClicked(string url)              // ⌘ and a click on a link in a cell (MarkdownEditor's, as in the text)
    readonly property string hoveredLink: {
        for (let i = 0; i < drawn.count; i++) {
            const t = drawn.itemAt(i)
            if (t && t.hoveredLink) return t.hoveredLink
        }
        return ""
    }

    readonly property real room: Math.max(16, Math.floor(doc.area.width))
    // Each table's size by its Markdown, at the text's width and in its font: [w, h, anywhere]. Learnt once each, as the
    // text is drawn at every key
    property var sizes: ({})
    property string sizedAt: ""
    readonly property string font: c.font + "/" + Theme.size.text
    // Another font or text size (Settings › Appearance): each table measured anew, or its room would stay the old size
    onFontChanged: if (doc.tables.length) Qt.callLater(redraw)

    // A search's words are marked in it as in the rest of the text (doc.words)
    function html(md) { return Markdown.mark(Table.html(md.split("\n"), Markdown.inline, c, true), doc.words || [], c) }

    // Its size as drawn, [w, h] (LiveMarkdown's opts.table.size)
    function size(lines) {
        if (sizedAt !== room + "/" + font) { sizes = {}; sizedAt = room + "/" + font }
        const md = lines.join("\n")
        let s = sizes[md]
        if (!s) {
            meter.wrapMode = Text.Wrap
            meter.text = html(md)
            let anywhere = false
            if (meter.contentWidth > room + 0.5) { meter.wrapMode = Text.WrapAnywhere; anywhere = true }
            s = [Math.max(1, Math.min(room, Math.ceil(meter.contentWidth))), Math.max(1, Math.ceil(meter.contentHeight)), anywhere]
            sizes[md] = s
        }
        return [s[0], s[1]]
    }
    // The tables drawn, as the text was last drawn; drawnAt counts the draws, as a place in the text moves with each
    // (another width, a picture's size learnt) while the text itself may be the same
    property var list: []
    property int drawnAt: 0
    Connections {
        target: root.doc
        function onTablesChanged() { root.list = root.doc.raw ? [] : root.doc.tables.filter(t => t.drawn); root.drawnAt++ }
    }

    function anywhere(md) { const s = sizes[md]; return !!(s && s[2]) }

    // The text drawn again (another width, another look): each table measured anew
    function redraw() {
        sizes = {}
        doc.render(doc.anchor(), doc.area.cursorPosition)
    }

    // Measures a table, unseen
    Text {
        id: meter
        visible: false
        width: root.room
        textFormat: Text.RichText
        font.family: root.c.font; font.pixelSize: Theme.size.text
    }

    // The tables over their room in the text, scrolling with it (children of the field); one in a selection tinted as
    // the selection is
    Item {
        parent: root.doc.area
        anchors.fill: parent
        Repeater {
            id: drawn
            // By count: a table's Text stays as the text is drawn again at each key, laid out again only when it changes
            model: root.list.length
            Text {
                id: table
                required property int index
                readonly property var modelData: root.list[index] || { from: 0, md: "" }
                readonly property rect at: root.drawnAt > 0 ? root.doc.area.positionToRectangle(modelData.from) : Qt.rect(0, 0, 0, 0)
                // On the line's baseline, as Qt puts the room, which is the line's height itself
                x: at.x; y: at.y + Math.max(0, at.height - implicitHeight)
                width: root.room
                textFormat: Text.RichText
                wrapMode: root.anywhere(modelData.md) ? Text.WrapAnywhere : Text.Wrap
                text: root.html(modelData.md)
                font.family: root.c.font; font.pixelSize: Theme.size.text
                color: root.c.body
                // A click writes in it: the cursor to its start, where its Markdown shows; ⌘ and a click opens a link
                TapHandler {
                    acceptedModifiers: Qt.NoModifier
                    onTapped: {
                        root.doc.area.forceActiveFocus()
                        root.doc.area.cursorPosition = table.modelData.from
                    }
                }
                TapHandler {
                    acceptedModifiers: Qt.ControlModifier | Qt.MetaModifier
                    onTapped: ev => {
                        const l = table.linkAt(ev.position.x, ev.position.y)
                        if (l) root.linkClicked(l)
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    color: root.c.textSel
                    opacity: 0.5
                    // Only a table selected whole is drawn so: one a selection ends in is its Markdown (MarkdownDoc.showLine)
                    visible: root.doc.selectionStart <= table.modelData.from && table.modelData.to <= root.doc.selectionEnd
                }
            }
        }
    }
}
