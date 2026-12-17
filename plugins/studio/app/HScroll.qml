import QtQuick
import qs

// A sideways scroll for a Flickable too wide for its place (the bottom panel in a narrow window, the Mixer's columns,
// #5350): a bar under it to drag (or click beside the handle to jump there), and the wheel anywhere over `area`, a mouse's
// up and down or a touchpad's swipe either way. Shown only when there is something to scroll, so a bar is never there
// for nothing. The view is meant to be `interactive: false`: its own wheel and drag handling took the wheel away from
// this one in Qt's order (and a drag belongs to the knobs and lists in it).
Item {
    id: bar
    required property QtObject c
    required property Flickable view
    property Item area: view                  // where the wheel scrolls it
    readonly property real room: Math.max(0, view.contentWidth - view.width)
    readonly property bool canScroll: room > 0.5
    readonly property real handleWidth: Math.max(36, width * view.width / Math.max(1, view.contentWidth))
    objectName: "hscroll"
    visible: canScroll
    height: 10

    function scrollTo(x) { view.contentX = Math.max(0, Math.min(room, x)) }
    function scrollBy(dx) { scrollTo(view.contentX + dx) }
    // The window shrunk past where the view stood: back within its ends
    onRoomChanged: if (view.contentX > room) view.contentX = room

    // A knob under the pointer turns with the wheel's up and down (Knob.qml) and a list scrolls with it; anywhere else,
    // and a sideways swipe everywhere, scrolls this. One handler a way: a WheelHandler only hears its own orientation.
    // A touchpad's pixels as they come, a wheel's notch 60 px.
    function wheelBy(px, angle) { scrollBy(-(px !== 0 ? px : angle / 2)) }
    // Over the area, and over the bar itself, which may sit outside it (the bottom panel's, in its margin)
    component SideWheel: WheelHandler {
        target: null
        enabled: bar.canScroll
        onWheel: e => orientation === Qt.Vertical ? bar.wheelBy(e.pixelDelta.y, e.angleDelta.y)
                                                  : bar.wheelBy(e.pixelDelta.x, e.angleDelta.x)
    }
    SideWheel { parent: bar.area; orientation: Qt.Vertical }
    SideWheel { parent: bar.area; orientation: Qt.Horizontal }
    SideWheel { orientation: Qt.Vertical }
    SideWheel { orientation: Qt.Horizontal }

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width; height: 4; radius: 2
        color: bar.c.line
        opacity: 0.35
    }
    Rectangle {
        id: handle
        objectName: "hscrollHandle"
        anchors.verticalCenter: parent.verticalCenter
        x: bar.room > 0 ? bar.view.contentX / bar.room * (bar.width - width) : 0
        width: bar.handleWidth
        height: drag.pressed || drag.containsMouse ? 6 : 4
        radius: height / 2
        color: drag.pressed ? bar.c.dim : drag.containsMouse ? bar.c.faint : bar.c.line
    }
    MouseArea {
        id: drag
        anchors.fill: parent
        anchors.topMargin: -4; anchors.bottomMargin: -2
        hoverEnabled: true
        preventStealing: true
        cursorShape: Qt.PointingHandCursor
        property real grab: 0                 // where in the handle it was taken
        function follow(mx) { bar.scrollTo((mx - grab) / Math.max(1, bar.width - handle.width) * bar.room) }
        onPressed: m => {
            // Beside the handle: the handle's middle comes to the pointer, and the drag goes on from there
            grab = m.x >= handle.x && m.x <= handle.x + handle.width ? m.x - handle.x : handle.width / 2
            follow(m.x)
        }
        onPositionChanged: m => { if (pressed) follow(m.x) }
    }
}
