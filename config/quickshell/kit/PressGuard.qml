import QtQuick

// Put inside a layer over the window (a panel, a menu, the key sheet) so a click on it goes no further (#3934). In Qt 6
// a MouseArea that accepts a press doesn't stop it: once a pointer handler in the layer (an icon's TapHandler, with the
// default DragThreshold policy) has taken a passive grab, the press goes on to the handlers under the layer too, and a
// task row there opened on the same click. This handler takes the press for the layer (ReleaseWithinBounds, as the
// number chip's in #3916); it takes it only from handlers, never from an item, and gives it up to anything that asks, so
// the layer's own fields, buttons and scrolling keep working.
//
// A layer that closes on a click outside its card closes on the click (MouseArea's onClicked), not on the press: closed on
// the press, the layer was gone before the release, and the release went on to the row under it (a menu's, the key
// sheet's).
TapHandler {
    gesturePolicy: TapHandler.ReleaseWithinBounds
    acceptedButtons: Qt.AllButtons
    grabPermissions: PointerHandler.CanTakeOverFromHandlersOfSameType | PointerHandler.CanTakeOverFromHandlersOfDifferentType
                     | PointerHandler.ApprovesTakeOverByAnything
}
