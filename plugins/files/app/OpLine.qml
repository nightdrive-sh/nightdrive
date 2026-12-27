import QtQuick
import qs
import qs.kit

// A copy under way as a line at the window's bottom, where the sidebar isn't on show (OpRow is the sidebar's): the bar
// along its top edge, the words and Stop. A click shows more (OpCard).
Item {
    id: line
    required property QtObject c
    required property var modelData
    required property var app
    implicitHeight: 40
    Rectangle { anchors.fill: parent; color: hover.hovered || line.app.opCard.job === line.modelData ? line.c.hover : "transparent" }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: p => { if (!stop.visible || !stop.contains(stop.mapFromItem(line, p.position))) line.app.opCard.turn(line.modelData, line) } }
    AppProgress { c: line.c; width: parent.width; height: 2; radius: 0; value: line.modelData ? line.modelData.value : 0; busy: !!line.modelData && line.modelData.busy }
    OpText {
        id: title
        c: line.c
        x: 16; anchors.verticalCenter: parent.verticalCenter
        width: Math.min(implicitWidth, line.width - 32 - status.implicitWidth - (stop.visible ? stop.width + 10 : 0))
        text: line.modelData ? line.modelData.title : ""
        color: line.c.text; font.pixelSize: Theme.size.small
    }
    OpText {
        id: status
        c: line.c
        anchors.left: title.right; anchors.verticalCenter: parent.verticalCenter
        text: line.modelData ? "  ·  " + line.modelData.status : ""
        font.pixelSize: Theme.size.small
    }
    AppButton {
        id: stop
        visible: !!line.modelData && line.modelData.stoppable
        anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
        c: line.c; label: "Stop"
        onClicked: line.modelData.stop()
    }
}
