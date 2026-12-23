import QtQuick
import qs.access as Access
import qs.displays as Displays

// A row's own page that is no list of rows but a view of its own (SettingsPage.qml's kind "view"): the screens to drag, and
// Claude's access. Made as it opens and gone as it is left. The window's one AppKeys does its keys too, so a view says:
//   list                    what has the keys
//   rows, index, pick(i)    what j k go through
//   open()                  ⏎ on the picked one
//   own, ownRepeats         its own keys, over the window's (kit/AppKeys.qml)
//   show(what)              opened at something in it: an output, an area
Loader {
    id: pane
    required property QtObject c
    required property Item behind           // the window's content, off under a view's panel
    required property Item over             // what its panels fill
    property string name: ""                // "": none
    property bool shows: true
    signal said(string text, bool danger)
    signal leaving()
    sourceComponent: name === "displays" ? displays : name === "access" ? access : null

    Component {
        id: displays
        Displays.ArrangeView {
            c: pane.c
            shows: pane.shows && pane.visible
            onSaid: (text, danger) => pane.said(text, danger)
        }
    }
    Component {
        id: access
        Access.AccessView { c: pane.c; behind: pane.behind; over: pane.over; onLeaving: pane.leaving() }
    }
}
