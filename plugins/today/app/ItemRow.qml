import QtQuick
import qs
import qs.kit

// One row of the review: a section's heading (its glyph, name and count), an item (its title with when at its right,
// a quieter line under it: the calendar, the list and #N, why; Mail's and Inbox's sizes, Jari 5.12.), or a note under a
// heading (nothing there, Claude at work, an error). An event has its calendar's colour as a dot (dot: AppRow is a
// Rectangle, whose color is its ground); one already over is dimmed.
AppRow {
    id: row
    required property int index
    required property string kind
    required property string title
    required property string glyph
    required property string when
    required property string detail
    required property int count
    required property string dot
    required property string tone
    required property bool dim
    property bool narrow: false
    signal picked()
    signal opened()

    readonly property bool head: kind === "head"
    readonly property color toneColor: tone === "danger" ? c.danger : tone === "warning" ? c.warning
        : tone === "ok" ? c.ok : tone === "accent" ? c.accent : c.dim
    width: ListView.view ? ListView.view.width : 0
    implicitHeight: head ? headText.implicitHeight + (index === 0 ? 8 : 26) : body.implicitHeight + (kind === "note" ? 14 : 20)
    // Only items are picked: a heading and a note have no ground
    color: kind === "item" ? (selected ? c.sel : hovered ? c.hover : "transparent") : "transparent"
    border.color: kind === "item" && selected && active ? c.frame : "transparent"

    TapHandler { enabled: row.kind === "item"; onTapped: row.picked(); onDoubleTapped: row.opened() }

    // A heading: glyph, name, count
    Row {
        id: headText
        visible: row.head
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        anchors.bottom: parent.bottom; anchors.bottomMargin: 4
        spacing: 8
        Text {
            text: Icons.g(row.glyph); color: row.c.dim
            font.family: Icons.familyLight; font.pixelSize: 15
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: row.title; color: row.c.title
            font.family: row.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
        }
        Text {
            visible: row.count > 0
            text: row.count; color: row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.body
            anchors.baseline: parent.children[1].baseline
        }
    }

    // An item, or a note
    Item {
        id: body
        visible: !row.head
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        anchors.right: parent.right; anchors.rightMargin: row.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        implicitHeight: row.kind === "note" ? noteText.implicitHeight
            : titleText.implicitHeight + (row.detail !== "" ? 3 + detailText.implicitHeight : 0)

        Text {
            id: noteText
            visible: row.kind === "note"
            width: body.width
            text: row.kind === "note" ? row.title : ""
            color: row.tone ? row.toneColor : row.c.faint
            wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; textFormat: Text.PlainText
            font.family: row.c.font; font.pixelSize: Theme.size.body
        }

        // The calendar's colour, before the title
        Rectangle {
            visible: row.kind === "item" && row.dot !== ""
            width: 6; height: 6; radius: 3
            x: -10
            y: (titleText.lineH - height) / 2
            color: row.dot || "transparent"
            opacity: row.dim ? 0.5 : 1
        }
        // The title, and when at its right (an event's time, a mail's day), as Mail's and Inbox's rows
        Text {
            id: titleText
            readonly property real lineH: fm.height
            visible: row.kind === "item"
            width: body.width - (whenText.text ? whenText.implicitWidth + 12 : 0)
            text: row.title
            textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1
            color: row.dim ? row.c.faint : row.selected ? row.c.title : row.c.text
            font.family: row.c.font; font.pixelSize: Theme.size.text
            font.weight: row.selected ? Theme.weight.medium : Theme.weight.normal
            FontMetrics { id: fm; font: titleText.font }
        }
        Text {
            id: whenText
            visible: row.kind === "item" && text !== ""
            anchors.right: parent.right
            y: (titleText.lineH - height) / 2
            text: row.kind === "item" ? row.when : ""
            color: row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.small
        }
        // The quieter line under it: the calendar and place, the list and #N, why
        Text {
            id: detailText
            visible: row.kind === "item" && row.detail !== ""
            y: titleText.height + 3
            width: body.width
            text: row.detail; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1
            color: row.tone ? row.toneColor : row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.body
        }
    }
}
