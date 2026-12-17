import QtQuick
import qs
import qs.kit

// One row of the review, from Store's rows (r: the row's roles, rowIndex its place): a section's heading (its sidebar
// icon in the theme's primary, its name, and its count in a faint ground, #5037; a click shows the part whole), an item (its
// title with when at its right, a quieter line under it: the calendar and place, the list and #N, why; Mail's and
// Inbox's sizes), a card's Show all or a part's "N more in Mail" (opens the app), or a note (nothing there, Claude at
// work, an error). An event's calendar colour is a dot after its title; one already over is dimmed. A quick task has its
// own icon before its title (glyph too, #4518: mark, not headMark). Used by the section's list and Overview's cards alike.
AppRow {
    id: row
    property var r: ({})
    // r is gone for a moment while Store rebuilds its rows: an empty row meanwhile
    readonly property var d: r || ({})
    property int rowIndex: -1
    signal picked()
    signal opened()
    signal headClicked()

    readonly property string kind: d.kind || ""
    readonly property bool head: kind === "head"
    readonly property bool item: kind === "item"
    readonly property color toneColor: d.tone === "danger" ? c.danger : d.tone === "warning" ? c.warning
        : d.tone === "ok" ? c.ok : d.tone === "accent" ? c.accent : c.dim
    implicitHeight: head ? headText.implicitHeight + 14 : body.implicitHeight + (kind === "note" ? 14 : kind === "more" ? 16 : 20)
    // Items, Show all and N more are picked: a heading and a note have no ground
    color: (item || kind === "more") ? (selected ? c.sel : hovered ? c.hover : "transparent") : "transparent"
    border.color: (item || kind === "more") && selected && active ? c.frame : "transparent"

    TapHandler {
        enabled: row.item || row.kind === "more" || row.head
        onTapped: row.head ? row.headClicked() : row.kind === "more" ? row.opened() : row.picked()
        onDoubleTapped: if (row.item) row.opened()
    }
    HoverHandler { enabled: row.head || row.kind === "more"; cursorShape: Qt.PointingHandCursor }

    // A heading: its section's icon (Store's sections, the sidebar's), name and count. The icon is outside the Row, so
    // its line height doesn't change the heading's; the name starts where a quick task's title does after its icon
    Text {
        id: headMark
        visible: row.head && !!row.d.glyph
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        y: headText.y + headName.y + (headName.height - height) / 2
        text: visible ? Icons.g(row.d.glyph) : ""
        color: row.c.primary
        font.family: Icons.familyLight; font.pixelSize: 16
    }
    Row {
        id: headText
        visible: row.head
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad + (headMark.visible ? 26 : 0)
        anchors.bottom: parent.bottom; anchors.bottomMargin: 4
        spacing: 8
        Text {
            id: headName
            text: row.head ? row.d.title : ""; color: row.c.title
            font.family: row.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
        }
        // The count in a faint rounded ground, only just told from the card. No higher than the name's line, so the
        // heading keeps its height; one digit's is as wide as it is high
        Rectangle {
            visible: row.head && row.d.count > 0
            anchors.verticalCenter: headName.verticalCenter
            height: countText.implicitHeight + 2
            width: Math.max(height, countText.implicitWidth + 12)
            radius: 6
            color: Qt.rgba(row.c.dim.r, row.c.dim.g, row.c.dim.b, 0.12)
            Text {
                id: countText
                anchors.centerIn: parent
                text: row.head ? row.d.count : ""; color: row.c.dim
                font.family: row.c.font; font.pixelSize: Theme.size.small
            }
        }
    }

    Text {
        id: mark
        visible: row.item && !!row.d.glyph
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        y: body.y + (titleText.lineH - height) / 2
        text: visible ? Icons.g(row.d.glyph) : ""
        color: row.selected ? row.c.title : row.c.dim
        font.family: Icons.familyLight; font.pixelSize: 16
    }
    Item {
        id: body
        visible: !row.head
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad + (mark.visible ? 26 : 0)
        anchors.right: parent.right; anchors.rightMargin: row.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        implicitHeight: !row.item ? lineText.implicitHeight
            : titleText.implicitHeight + (row.d.detail ? 3 + detailText.implicitHeight : 0)

        // A note, Show all or N more
        Text {
            id: lineText
            visible: !row.item
            width: body.width
            text: row.item ? "" : (row.d.title || "") + (row.kind === "more" ? "  →" : "")
            color: row.kind === "more" ? (row.selected ? row.c.title : row.c.dim) : row.d.tone ? row.toneColor : row.c.faint
            wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; textFormat: Text.PlainText
            font.family: row.c.font; font.pixelSize: Theme.size.body
        }

        // The title, its calendar's dot after it, and when at the right (an event's time, a mail's day)
        Text {
            id: titleText
            readonly property real lineH: fm.height
            visible: row.item
            width: Math.min(implicitWidth, body.width - (whenText.text ? whenText.implicitWidth + 12 : 0) - (dot.visible ? 16 : 0))
            text: row.item ? row.d.title : ""
            textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1
            color: row.d.dim ? row.c.faint : row.selected ? row.c.title : row.c.text
            font.family: row.c.font; font.pixelSize: Theme.size.text
            font.weight: row.selected ? Theme.weight.medium : Theme.weight.normal
            FontMetrics { id: fm; font: titleText.font }
        }
        Rectangle {
            id: dot
            visible: row.item && !!row.d.dot
            width: 7; height: 7; radius: 3.5
            x: titleText.width + 8
            y: (titleText.lineH - height) / 2
            color: row.d.dot || "transparent"
            opacity: row.d.dim ? 0.5 : 1
        }
        Text {
            id: whenText
            visible: row.item && text !== ""
            anchors.right: parent.right
            y: (titleText.lineH - height) / 2
            text: row.item ? row.d.when || "" : ""
            color: row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.small
        }
        // The quieter line under it: the calendar and place, the list and #N, why
        Text {
            id: detailText
            visible: row.item && !!row.d.detail
            y: titleText.height + 3
            width: body.width
            text: row.item ? row.d.detail || "" : ""
            textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1
            color: row.d.tone ? row.toneColor : row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.body
        }
    }
}
