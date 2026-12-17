import QtQuick
import qs
import qs.kit

// A book's contents (t in a book): its chapters by name, the one being read marked; ⏎ or a click opens one at its start.
// A long chapter comes in several parts (lib/epub.py): only the part that opens it is listed.
AppPanel {
    id: root
    property var titles: []
    property var opens: []
    property int current: 0
    signal picked(int n)
    signal closed()
    visible: false
    cardWidth: 560

    // The parts that open a chapter, and the one the reader is in (the last opening at or before the current part)
    readonly property var rows: {
        const r = []
        for (let i = 0; i < titles.length; i++) if (opens[i] && titles[i]) r.push({ n: i, title: titles[i] })
        return r
    }
    readonly property int here: {
        let h = -1
        for (let i = 0; i < rows.length; i++) if (rows[i].n <= current) h = i
        return h
    }
    property int sel: 0
    function open() {
        if (!rows.length) return
        sel = Math.max(0, here)
        visible = true
        forceActiveFocus()
        list.positionViewAtIndex(sel, ListView.Center)
    }
    function close() { visible = false; closed() }
    function pick(i) { const r = rows[i]; if (!r) return; close(); picked(r.n) }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape || k === Qt.Key_T) close()
        else if (k === Qt.Key_Down || k === Qt.Key_J) sel = Math.min(rows.length - 1, sel + 1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) sel = Math.max(0, sel - 1)
        else if (k === Qt.Key_Home) sel = 0
        else if (k === Qt.Key_End) sel = rows.length - 1
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) pick(sel)
        e.accepted = true
    }

    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; width: parent.width - escHint.width; text: "Contents"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "esc"; tint: root.c.faint }
    }
    ListView {
        id: list
        width: parent.width
        height: Math.min(contentHeight, 44 * 11)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: root.rows
        currentIndex: root.sel
        highlightFollowsCurrentItem: false
        onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: Rectangle {
            id: row
            required property var modelData
            required property int index
            width: list.width; height: 44; radius: 8
            color: index === root.sel ? c.sel : rowHover.hovered ? c.hover : "transparent"
            HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: root.pick(row.index) }
            Text {
                anchors.left: parent.left; anchors.leftMargin: 14
                anchors.right: mark.left; anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: row.modelData.title
                color: row.index === root.here ? c.title : c.text
                font.family: root.c.font; font.pixelSize: Theme.size.body
            }
            Text {
                id: mark
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                visible: row.index === root.here
                text: "reading"
                color: c.primary; font.family: root.c.font; font.pixelSize: Theme.size.caption
            }
        }
    }
}
