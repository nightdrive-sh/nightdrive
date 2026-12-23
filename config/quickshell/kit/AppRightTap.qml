import QtQuick

// A right click (a row's menu, a link's), or a finger held still for half a second (#5841), in place of a TapHandler
// with acceptedButtons: Qt.RightButton. That one takes every tap of a finger too, as a touch has no button to tell
// apart: the tap picked the row and opened its menu over it (#5824). A short tap is the plain TapHandler's beside it.
// tapped(point, button) as TapHandler's; read the place from its `point`, as a click's isn't in this handler's own.
// The two below tell the click and the hold. This one has the `tapped` for both (a TapHandler's own can't be sent with
// the hold's point) and follows the finger until it lifts, also past where the hold ends by its moving.
PointHandler {
    id: root
    signal tapped(var point, int button)
    // A finger has opened the menu and is still down: a drag beside it keeps still (`enabled: !menuTap.held`)
    property bool held: false
    acceptedDevices: PointerDevice.TouchScreen
    onActiveChanged: if (!active) held = false

    readonly property TapHandler click: TapHandler {
        parent: root.parent
        enabled: root.enabled
        acceptedButtons: Qt.RightButton
        acceptedDevices: PointerDevice.AllDevices & ~PointerDevice.TouchScreen
        onTapped: (point, button) => root.tapped(point, button)
    }
    // Its time is Qt's own (GTK's 500 ms on the desk, 800 without its theme), the one after which the plain TapHandlers no longer take the release as a tap: a
    // shorter one here would open the menu and then pick or open the row under it. A move past a tap's (a scroll) ends it
    readonly property TapHandler hold: TapHandler {
        parent: root.parent
        enabled: root.enabled
        acceptedDevices: PointerDevice.TouchScreen
        onLongPressed: { root.held = true; root.tapped(point, Qt.RightButton) }
    }
}
