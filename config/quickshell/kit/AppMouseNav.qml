import QtQuick

// The mouse's back and forward buttons (#4947), over the whole window: `AppMouseNav { onBack: …; onForward: … }`, a
// child of the window's content. Each app with levels or a history says what they do, as its own back key does.
//
// Over everything (z), but it takes only those two buttons: a left or right click, a hover and a wheel go on to what
// is under it, so no MouseArea or text selection misses one (a TapHandler for those up here would keep them, #3985).
// enabled: false (a panel or question open over the window) lets them pass by.
//
// Two fingers sideways on the touchpad do the same (AppSwipeNav, #6210), once the app says where there is something to
// go to: canBack and canForward. swipe: false leaves the buttons alone (Photos, where the swipe turns the photo).
Item {
    id: nav
    anchors.fill: parent
    z: 100

    property bool canBack: false
    property bool canForward: false
    property bool swipe: true
    signal back()
    signal forward()

    TapHandler {
        acceptedButtons: Qt.BackButton | Qt.ForwardButton
        // A touch has no button, so every tap of a finger would come here too, as forward (AppRightTap, #5824)
        acceptedDevices: PointerDevice.AllDevices & ~PointerDevice.TouchScreen
        onTapped: (point, button) => button === Qt.BackButton ? nav.back() : nav.forward()
    }
    AppSwipeNav { anchors.fill: parent; enabled: nav.enabled && nav.swipe; nav: nav }
}
