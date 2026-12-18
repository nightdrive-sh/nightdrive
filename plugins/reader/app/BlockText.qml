import QtQuick
import "Flow.js" as Flow

// One block of an article's text, set the same way where it is measured and where a page shows a piece of it
// (ArticleView.qml): its face, size and fixed line height by kind (p, h, q, li, pre). The first paragraph can open with
// a drop cap three lines high: its first letter is left out here and drawn beside the first three lines, which
// lineLaidOut moves aside; when it is shorter, the next paragraph's first lines go beside the cap too (capRoom).
Text {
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

    textFormat: Text.StyledText
    wrapMode: Text.Wrap
    lineHeightMode: Text.FixedHeight
    lineHeight: lineH
    font.family: kind === "h" ? t.display : kind === "pre" ? c.mono : t.text
    font.pixelSize: kind === "h" ? t.sub : kind === "pre" ? t.pre : kind === "q" ? t.quote : t.body
    font.italic: kind === "q"
    font.weight: kind === "h" ? Font.DemiBold : Font.Normal
    leftPadding: kind === "q" ? 26 : kind === "li" ? 30 : 0
    color: kind === "h" ? c.title : kind === "q" ? c.text : c.body
    linkColor: c.accent
    text: !block ? "" : dropCap ? block.h.slice(1) : block.h
    // StyledText drops leading spaces, so the indent and the drop cap's room are made here, a line at a time
    onLineLaidOut: line => {
        let dx = 0
        if (dropCap ? line.number < capLines : line.number < capRoom) dx += capWidth
        if (indent && line.number === 0) dx += indentWidth
        if (dx) { line.x += dx; line.width -= dx }
    }
}
