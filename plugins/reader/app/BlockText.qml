import QtQuick
import "Flow.js" as Flow

// One block of an article's text, set the same way where it is measured and where a page shows a piece of it
// (ArticleView.qml): its face, size and fixed line height by kind (p, h, q, li, pre). The first paragraph can open with
// a drop cap three lines high: its first letter is left out here and drawn beside the first three lines; when it is
// shorter, the next paragraph's first lines go beside the cap too (capRoom).
// A TextEdit, not a Text, so it can be selected (TextSelect.qml, #5411): Text tells no character's place. TextEdit has
// no lineLaidOut to move lines aside, so the room beside the cap is an empty table floated left, as many lines high,
// which the lines run around just as they did (Qt sets the same lines either way); the indent is CSS text-indent. The
// table takes two places before the text (base): the selection's places (pos) are the text's own, from 0.
TextEdit {
    id: b
    required property var block
    required property QtObject t
    required property QtObject c
    property bool dropCap: false
    property bool indent: false             // a paragraph after a paragraph: its first line indented, as in print
    property real capWidth: 0
    property int capRoom: 0                 // lines beside the drop cap of a short paragraph before (Flow.capFlow)
    property real indentWidth: Math.round(font.pixelSize * 1.4)
    readonly property string kind: block ? block.t : "p"
    readonly property int lineH: kind === "h" ? t.subLine : kind === "pre" ? t.preLine : t.bodyLine
    readonly property int capLines: Flow.CAP_LINES

    // The selection (TextSelect.qml): key is the block's index, hit the item whose bounds are this piece's (a page
    // shows a paragraph clipped to its lines); measure: the copy measured out of sight, which only gives the text
    property var sel: null
    property int key: -1
    property Item hit: b
    property bool measure: false

    readonly property int beside: !block ? 0 : dropCap ? capLines : capRoom
    readonly property int base: beside > 0 && capWidth > 0 ? 2 : 0
    // The lines the text is set in, the table beside it left out (a paragraph shorter than the cap: Flow.capFlow)
    property int lines: 1
    function count() {
        if (length <= base) { lines = 1; return }
        const r = positionToRectangle(length)
        lines = Math.max(1, Math.floor((r.y + 1 - topPadding) / lineH) + 1)
    }
    // The first line's baseline, where the drop cap's capitals line up (DropCap.qml). Not baselineOffset: Qt sets a
    // fixed-height line's words at its foot, which baselineOffset doesn't know, so it was some 10 px high (#5436).
    // The line's place from the layout, read again whenever the lines may have moved.
    FontMetrics { id: metrics; font: b.font }
    readonly property real firstBaseline: {
        lines; width; lineH; contentHeight; text
        return positionToRectangle(base).y + metrics.ascent
    }
    onLineCountChanged: count()
    onContentHeightChanged: count()
    onWidthChanged: count()

    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap
    readOnly: true
    selectByMouse: false                    // TextSelect.qml's area does it, across blocks
    activeFocusOnPress: false
    persistentSelection: true
    font.family: kind === "h" ? t.display : kind === "pre" ? c.mono : t.text
    font.pixelSize: kind === "h" ? t.sub : kind === "pre" ? t.pre : kind === "q" ? t.quote : t.body
    font.italic: kind === "q"
    font.weight: kind === "h" ? Font.DemiBold : Font.Normal
    leftPadding: kind === "q" ? 26 : kind === "li" ? 30 : 0
    color: kind === "h" ? c.title : kind === "q" ? c.text : c.body
    selectionColor: c.textSel
    selectedTextColor: c.textSelText
    // The blocks' HTML (lib/article.py): <b> <i> <a href> <br> only, which Text's StyledText and rich text read alike
    text: {
        if (!block) return ""
        const words = (dropCap ? block.h.slice(1) : block.h).replace(/<a\s/gi, "<a style=\"color:" + c.accent + "\" ")
        const room = base ? "<table style=\"float:left\" width=\"" + Math.ceil(capWidth) + "\" height=\"" + beside * lineH
                            + "\" cellspacing=\"0\" cellpadding=\"0\" border=\"0\"><tr><td></td></tr></table>" : ""
        return room + "<p style=\"margin:0; line-height:" + lineH + "px; -qt-line-height-type:fixed;"
               + (indent ? " text-indent:" + indentWidth + "px;" : "") + "\">" + words + "</p>"
    }

    // The selection's side (TextSelect.qml)
    function size() { return Math.max(0, length - base) }
    function posAt(x, y) { return Math.max(0, Math.min(size(), positionAt(x, y) - base)) }
    // The words from s to e as plain text, the drop cap's letter with them from the start; a <br> as a new line
    function plain(s, e) {
        const words = getText(base + s, base + e).replace(/\u2028/g, "\n")
        return (dropCap && s === 0 && block ? block.h.charAt(0) : "") + words
    }
    function show(s, e) { if (e > s) select(base + s, base + e); else deselect() }

    Component.onCompleted: if (sel) sel.add(b)
    Component.onDestruction: if (sel) sel.remove(b)
}
