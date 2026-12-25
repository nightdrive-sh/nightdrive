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
//   at                      where it is now, as show() takes it (SettingsKeep.qml)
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

    // What a view reads and writes with outlives it: a choice made just before Esc is still being written. Made as first needed
    readonly property var made: ({})
    function kept(name, component) { return made[name] || (made[name] = component.createObject(pane)) }
    Component {
        id: deskMade
        Displays.Desk {
            follows: pane.name === "displays" && pane.shows && pane.visible
            onSaid: (text, danger) => pane.said(text, danger)
        }
    }
    Component {
        id: storeMade
        Access.Store { onErrorChanged: if (error !== "" && pane.name !== "access") pane.said(error, true) }     // in the view it shows by itself
    }
    Component {
        id: displays
        Displays.ArrangeView {
            c: pane.c
            desk: pane.kept("desk", deskMade)
            onSaid: (text, danger) => pane.said(text, danger)
        }
    }
    Component {
        id: access
        Access.AccessView {
            c: pane.c; behind: pane.behind; over: pane.over
            store: pane.kept("store", storeMade)
            onLeaving: pane.leaving()
            Component.onCompleted: store.read()
        }
    }
}
