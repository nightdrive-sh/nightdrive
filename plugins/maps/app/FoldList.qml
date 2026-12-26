import QtQuick

// One of the sidebar's lists of places (SideRows): the first `most` of them, and then a row that shows the rest, More…, or hides
// them again. The one picked shows in a folded list too, as its last, when it is among the rest.
QtObject {
    id: root
    property string name
    property var all: []
    property int most: 10
    property int current: -1            // the one picked, in all
    property bool open: false
    property bool moves: false          // its rows are in the user's own order: dragged, or ⌥↑ ⌥↓

    readonly property bool folded: !open && all.length > most
    readonly property int extra: folded && current >= most ? current : -1
    // Changes with what shows, not with each pick: its rows are made anew then
    readonly property var rows: !folded ? all : all.slice(0, most).concat(extra < 0 ? [] : [all[extra]])
    readonly property int rest: all.length - rows.length
    readonly property bool more: rest > 0 || open && all.length > most      // the row under them is there
    readonly property int count: rows.length + (more ? 1 : 0)
    readonly property int index: extra >= 0 ? most : current                // the picked one's row
}
