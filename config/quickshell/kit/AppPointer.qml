import QtQuick

// The frame of the row the keys are on (AppLook's frame) shows only after a key, as a browser's :focus-visible: the
// pointer moving in the window hides it until the next key, and brings back the hover colour a key put away
// (pointerAway). A press anywhere in the window hides it too, a click that didn't move the mouse as well (#4957). Put it
// in the item that holds the window's content (its RowLayout): a handler there hears the pointer over every part without
// taking it from them, as an item over them would. The app's key handlers call c.moved(e) (AppLook.qml).
HoverHandler {
    id: root
    required property QtObject c
    // A frame redrawn under a pointer standing still is no move (AppLook.track)
    onPointChanged: c.track(point.scenePosition)

    // The press, from a PointHandler beside this one on the same item: a handler can't hold another, and one more line
    // in every app's layout would be easy to miss. Its grab is passive, so a row's TapHandler or a drag under it still
    // gets the click; only an item that takes the press whole (a MouseArea) keeps it from this one.
    readonly property Component presses: Component {
        PointHandler {
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            onActiveChanged: if (active && typeof root.c.pressed === "function") root.c.pressed()
        }
    }
    Component.onCompleted: if (parent) presses.createObject(parent)
}
