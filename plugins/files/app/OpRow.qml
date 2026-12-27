import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// A copy under way at the sidebar's foot (Sidebar): what and where to, how far, and ✕ to stop this one. As tall and wide
// whatever file it is at. A click shows more (OpCard).
Rectangle {
    id: row
    required property QtObject c
    required property var modelData       // OpRun or OpUpload
    required property var app
    readonly property bool open: app.opCard.job === modelData
    Layout.fillWidth: true
    Layout.leftMargin: c.inset; Layout.rightMargin: c.inset
    implicitHeight: 60
    radius: 8
    color: open || hover.hovered ? c.hover : "transparent"
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: p => { if (!stop.visible || !stop.contains(stop.mapFromItem(row, p.position))) row.app.opCard.turn(row.modelData, row) } }

    readonly property int pad: c.compact ? 8 : 12
    OpText {
        c: row.c
        x: row.pad; y: 6; height: 22; width: parent.width - 2 * row.pad - (stop.visible ? stop.width : 0)
        verticalAlignment: Text.AlignVCenter
        text: row.modelData ? row.modelData.title : ""
        color: row.c.text; font.pixelSize: Theme.size.small
    }
    AppIconButton {
        id: stop
        visible: !!row.modelData && row.modelData.stoppable
        anchors.right: parent.right; anchors.rightMargin: row.pad - 5; y: 6
        implicitWidth: 22; implicitHeight: 22; glyphSize: 12
        c: row.c; glyph: "x"; tip: "Stop"; tipSide: "above"; tipAlign: "right"
        onClicked: row.modelData.stop()
    }
    AppProgress { c: row.c; x: row.pad; y: 31; width: parent.width - 2 * row.pad; value: row.modelData ? row.modelData.value : 0; busy: !!row.modelData && row.modelData.busy; ground: Qt.lighter(row.c.solid, 2.1) }
    OpText { c: row.c; x: row.pad; y: 39; width: parent.width - 2 * row.pad; text: row.modelData ? row.modelData.status : "" }
}
