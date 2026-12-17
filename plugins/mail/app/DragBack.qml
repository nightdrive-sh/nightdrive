import QtQuick

// Threads dragged out of the window and brought back before the drop (#4280). Past the window's edge the drag became
// the desktop's (OutDrag.qml), which the row's DragHandler no longer sees, so this DropArea over the window, on only
// while that drag runs, asks Actions which folder lies under it and moves the threads there on the drop. Apart from
// shell.qml, which puts it over the whole window.
DropArea {
    required property var ops           // Actions.qml
    anchors.fill: parent
    enabled: ops.outThreads !== null
    onEntered: drag => drag.accepted = true      // so the moves come; where it drops is positionChanged's
    onPositionChanged: drag => drag.accepted = ops.dragBack(mapToItem(null, drag.x, drag.y))
    onExited: ops.dragBack(Qt.point(-1, -1))
    onDropped: drop => drop.accepted = ops.dropBack()
}
