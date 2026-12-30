import QtQuick
import qs

// What is drawn with an AppText's own names (AppText.refDone, refPills, #6369): the check over a done one's see-through
// first character (RefMark.js), and under each its pill. Placed anew when the text or its lines change; never a part of
// the text's own size.
Item {
    id: root
    required property var area         // the AppText
    property var done: []              // the ids that are done
    property var spots: []             // [{ id, done, at, x, y, w, h, first }]: each name's box, first its #'s width

    function place() {
        const out = [], text = area.getText(0, area.length)
        for (const id of area.refIds) {
            const link = "ref:" + encodeURIComponent(id)
            for (let i = text.indexOf(id); i >= 0; i = text.indexOf(id, i + id.length)) {
                const a = area.positionToRectangle(i), b = area.positionToRectangle(i + 1)
                // The same characters elsewhere (in code, at the start of a longer number) aren't its link
                if (area.linkAt(a.x + 2, a.y + a.height / 2) !== link) continue
                const last = area.positionToRectangle(i + id.length - 1), end = area.positionToRectangle(i + id.length)
                if (last.y !== a.y) continue
                const to = end.y === a.y && end.x > last.x ? end.x - area.refPad : last.x + metrics.advanceWidth(id.slice(-1))
                out.push({ id: id, done: done.indexOf(id) >= 0, at: i, x: a.x, y: a.y, w: to - a.x, h: a.height, first: b.x - a.x })
            }
        }
        spots = out
    }
    function later() { Qt.callLater(root.place) }
    FontMetrics { id: metrics; font: root.area.font }
    onDoneChanged: later()
    Component.onCompleted: place()
    Connections {
        target: root.area
        function onTextChanged() { root.later() }
        function onWidthChanged() { root.later() }
        function onContentSizeChanged() { root.later() }
        function onFontChanged() { root.later() }
    }
    Repeater {
        model: root.spots
        Item {
            id: spot
            required property var modelData
            readonly property bool picked: root.area.selectionStart <= modelData.at && root.area.selectionEnd > modelData.at
            x: modelData.x; y: modelData.y
            width: modelData.w; height: modelData.h
            Rectangle {
                visible: root.area.refPills
                // At a line's start there is no room before the name, and what is outside the text may be cut
                readonly property real before: Math.min(root.area.refPad, spot.modelData.x)
                x: -before
                anchors.verticalCenter: parent.verticalCenter
                width: before + parent.width + root.area.refPad
                height: Math.round(root.area.font.pixelSize * 1.35)
                radius: height / 2
                readonly property color of: spot.modelData.done ? root.area.c.dim : root.area.c.primary
                color: Qt.rgba(of.r, of.g, of.b, 0.14)
            }
            // Selected, the # shows in the selection's colour, as it is copied
            Text {
                visible: spot.modelData.done && !spot.picked
                width: spot.modelData.first; height: parent.height
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText
                text: Icons.g("check")
                font.family: Icons.familyMedium; font.pixelSize: Math.round(root.area.font.pixelSize * 0.85)
                color: root.area.c.primary
            }
        }
    }
}
