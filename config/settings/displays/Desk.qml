import QtQuick

// The screens and their settings, with what writes them. ViewPane.qml makes it at the view's first opening and keeps it: gone
// with the view, it would take a change still being written along (Quickshell ends a Process with its object)
Item {
    id: desk
    property bool follows: true             // the view is there to be seen
    readonly property alias screens: screens
    readonly property alias ctl: ctl
    signal said(string text, bool danger)
    visible: false

    Screens {
        id: screens
        follows: desk.follows
        onChanged: desk.said("Arranged", false)
        onErrorChanged: if (error !== "") desk.said(error, true)
        onScreensChanged: ctl.refresh()     // a reload or a display plugged in: its settings may be new too
    }
    DisplayCtl {
        id: ctl
        onApplied: screens.refresh()        // a new scale or resolution resizes it, and display fits the arrangement
        onErrorChanged: if (error !== "") desk.said(error, true)
    }
}
