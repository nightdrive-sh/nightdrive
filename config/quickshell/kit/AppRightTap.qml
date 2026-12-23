import QtQuick

// A right click (a row's menu, a link's), in place of a TapHandler with acceptedButtons: Qt.RightButton. That one takes
// every tap of a finger too, as a touch has no button to tell apart: the tap picked the row and opened its menu over it
// (#5824). This one leaves the touch screen to the plain TapHandler beside it. `tapped(point, button)` as TapHandler's.
TapHandler {
    acceptedButtons: Qt.RightButton
    acceptedDevices: PointerDevice.AllDevices & ~PointerDevice.TouchScreen
}
