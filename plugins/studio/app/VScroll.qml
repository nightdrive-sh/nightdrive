import QtQuick
import qs

// A column of knobs that scrolls up and down once the panel's width has wrapped them past its height (#5350): an
// effect's knobs, an instrument's, the synth's in a narrow window. The wheel scrolls it then (the knobs in it leave the
// wheel to it: their `wheel` is bound to `!canScroll`), as do a touchpad and a drag of the slim bar at its right; when
// everything fits there is no bar and the knobs take the wheel again. Its children are laid out in a Column `width` wide.
Item {
    id: box
    required property QtObject c
    default property alias content: col.data
    property real spacing: 10
    readonly property bool canScroll: flick.contentHeight > flick.height + 0.5
    readonly property real contentWidth: width - (canScroll ? 10 : 0)
    readonly property alias flick: flick
    objectName: "vscroll"
    // Cut at its edges only while it scrolls: else a knob's tip (its value in units) shows over what's above it
    clip: canScroll

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.implicitHeight
        interactive: box.canScroll
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        // The window grew: no scroll left over past the end
        onContentHeightChanged: if (contentY > Math.max(0, contentHeight - height)) contentY = Math.max(0, contentHeight - height)
        Column {
            id: col
            width: box.contentWidth
            spacing: box.spacing
        }
        TouchScroll { view: flick; enabled: box.canScroll }
    }

    // The bar: where the view is, and a handle to drag
    Item {
        visible: box.canScroll
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: 10
        readonly property real room: Math.max(0, flick.contentHeight - flick.height)
        readonly property real handleHeight: Math.max(30, height * flick.height / Math.max(1, flick.contentHeight))
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 4; height: parent.height; radius: 2
            color: box.c.line; opacity: 0.35
        }
        Rectangle {
            id: vhandle
            objectName: "vscrollHandle"
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.room > 0 ? flick.contentY / parent.room * (parent.height - height) : 0
            width: vdrag.pressed || vdrag.containsMouse ? 6 : 4
            height: parent.handleHeight
            radius: width / 2
            color: vdrag.pressed ? box.c.dim : vdrag.containsMouse ? box.c.faint : box.c.line
        }
        MouseArea {
            id: vdrag
            anchors.fill: parent
            anchors.leftMargin: -2
            hoverEnabled: true
            preventStealing: true
            cursorShape: Qt.PointingHandCursor
            property real grab: 0
            function follow(my) {
                const p = parent
                flick.contentY = Math.max(0, Math.min(p.room, (my - grab) / Math.max(1, p.height - vhandle.height) * p.room))
            }
            onPressed: m => {
                grab = m.y >= vhandle.y && m.y <= vhandle.y + vhandle.height ? m.y - vhandle.y : vhandle.height / 2
                follow(m.y)
            }
            onPositionChanged: m => { if (pressed) follow(m.y) }
        }
    }
}
