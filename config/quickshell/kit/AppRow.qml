import QtQuick

// A list row's ground, for a ListView's delegate: the selected row's colour, or the fainter hover colour for the keyboard's
// place while the list isn't focused (marked) and under the pointer; checked rows (marked for what the keys do next,
// Files' marked files) have a bar in the theme's colour (c.checked). It fills the list's width; what it shows goes inside.
// The pointer's colour waits after a key (c.pointerAway), as on a Mac: a mouse left resting over the list kept its row
// lit beside the keys' one as the arrows went through it. It comes back when the mouse moves (AppPointer.qml).
// While rows are checked (c.marking), the keys' row that isn't one is only outlined (cursorOnly): filled, a row just
// unmarked with Ctrl-click looked marked still (#4949).
Rectangle {
    id: root
    required property QtObject c
    property bool selected: false
    property bool marked: false
    property bool checked: false
    property bool active: false         // the keys are in this list (Tab moves them between it and the sidebar): a frame
    property bool apart: false          // its list has no marks (a menu's, #5107): the window's marks elsewhere don't dim it
    // The pointer is on the row through something drawn over it: a button or chip beside this ground, not inside it,
    // whose own HoverHandler takes the hover from this one (Tasks' row and its Done, #4401). The row sets it from a
    // HoverHandler of its own, which as their ancestor stays hovered over them
    property bool alsoHovered: false
    readonly property bool hovered: (hover.hovered || alsoHovered) && !c.pointerAway
    readonly property bool cursorOnly: (selected || marked) && !checked && c.marking && !apart
    onCheckedChanged: c.countChecked(checked ? 1 : -1)
    Component.onCompleted: if (checked) c.countChecked(1)
    Component.onDestruction: if (checked) c.countChecked(-1)
    width: ListView.view ? ListView.view.width : implicitWidth
    radius: c.radius        // Tasks' corners (#3885), as a card's
    // The kit's colours for this state (AppLook.rowFill, rowLine): a row that changes its colour for a state of its own
    // (Files' drop on a folder) takes these for the rest, so the kit's rules still reach it
    readonly property color fill: c.rowFill(checked, selected, marked, hovered, apart)
    readonly property color line: c.rowLine(checked, selected, marked, active, apart)
    color: fill
    // The keys' frame (2 px) wins while they move; else a cursor beside marks keeps a thin line of its own
    border.color: line
    border.width: c.rowFramed(selected, active) ? 2 : 1
    // The pointer moving onto this row makes it the row ↓ ↑ j k pick; the list scrolling it under a still pointer
    // doesn't, and takes that away from the row it scrolled off (AppLook.stepFrom, #4155). The pointer
    // leaving the list keeps it: put aside, the mouse still marks the place
    HoverHandler {
        id: hover
        cursorShape: Qt.PointingHandCursor
        onPointChanged: if (hovered) root.c.hoverRow(root, point.scenePosition)
        onHoveredChanged: if (hovered) root.c.hoverRow(root, point.scenePosition)
    }
}
