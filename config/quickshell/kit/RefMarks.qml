import QtQuick
import qs
import "RefMark.js" as RefMark

// What is drawn with an AppText's own names (AppText.refDone, #6369): the pill under each, and on it the # as an icon,
// or a check for one that is done, over the see-through first character (RefMark.js). Placed anew when the text or its
// lines change; never a part of the text's own size.
Item {
    id: root
    required property var area         // the AppText
    property var done: []              // the ids that are done
    property var spots: []             // [{ id, done, at, x, y, w, h }]: each name's box, its pill's

    readonly property real px: area.font.pixelSize
    function place() {
        const out = [], text = area.getText(0, area.length)
        for (const id of area.refIds) {
            const link = "ref:" + encodeURIComponent(id)
            for (let i = text.indexOf(id); i >= 0; i = text.indexOf(id, i + id.length)) {
                const a = area.positionToRectangle(i)
                // The same characters elsewhere (in code, at the start of a longer number) aren't its link
                if (area.linkAt(a.x + 2, a.y + a.height / 2) !== link) continue
                const last = area.positionToRectangle(i + id.length - 1), end = area.positionToRectangle(i + id.length)
                if (last.y !== a.y) continue
                // At the line's end the next character is on another line: by the last one's width then
                const to = end.y === a.y && end.x > last.x ? end.x
                         : last.x + metrics.advanceWidth(id.slice(-1)) + Math.round(RefMark.RIGHT * px)
                out.push({ id: id, done: done.indexOf(id) >= 0, at: i, x: a.x, y: a.y, w: to - a.x, h: a.height })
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
            // Selected, the character itself shows, in the selection's colour
            readonly property bool picked: root.area.selectionStart <= modelData.at && root.area.selectionEnd > modelData.at
            x: modelData.x; y: modelData.y
            width: modelData.w; height: modelData.h
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: Math.round(root.px * 1.35)
                radius: height / 2
                readonly property color of: spot.modelData.done ? root.area.c.dim : root.area.c.primary
                color: Qt.rgba(of.r, of.g, of.b, 0.14)
            }
            Text {
                visible: !spot.picked
                x: Math.round(RefMark.LEFT * root.px)
                width: Math.round(RefMark.ICON * root.px); height: parent.height
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText
                text: Icons.g(spot.modelData.done ? "check" : "hash")
                font.family: Icons.familyMedium; font.pixelSize: width
                color: root.area.c.primary
            }
        }
    }
}
