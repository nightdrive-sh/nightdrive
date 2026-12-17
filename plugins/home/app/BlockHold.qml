import QtQuick

// A drag with the mouse of what it is in (#5095): "start", "over", "drop", "cancel", and where in the window. It takes the
// press over past the drag's threshold, so a drag is never a click; a finger scrolls the page. BlockDrag has it from there
DragHandler {
    id: root
    signal carried(string phase, point at)
    target: null
    acceptedButtons: Qt.LeftButton
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
    cursorShape: Qt.ClosedHandCursor
    onActiveChanged: root.carried(active ? "start" : "drop", centroid.scenePosition)
    onCentroidChanged: if (active) root.carried("over", centroid.scenePosition)
    onCanceled: root.carried("cancel", centroid.scenePosition)
}
