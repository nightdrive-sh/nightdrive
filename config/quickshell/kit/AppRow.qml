import QtQuick

// A list row's ground, for a ListView's delegate: the selected row's colour, or the fainter hover colour for the keyboard's
// place while the list isn't focused (marked) and under the pointer; checked rows (marked for what the keys do next,
// Files' marked files) have a bar in the theme's colour (c.checked). It fills the list's width; what it shows goes inside.
// The pointer's colour waits after a key (c.pointerAway), as on a Mac: a mouse left resting over the list kept its row
// lit beside the keys' one as the arrows went through it. It comes back when the mouse moves (AppPointer.qml).
Rectangle {
    id: root
    required property QtObject c
    property bool selected: false
    property bool marked: false
    property bool checked: false
    property bool active: false         // the keys are in this list (Tab moves them between it and the sidebar): a frame
    readonly property bool hovered: hover.hovered && !c.pointerAway
    width: ListView.view ? ListView.view.width : implicitWidth
    radius: c.radius        // Tasks' corners (#3885), as a card's
    color: checked ? (selected ? c.checkedPicked : c.checked) : selected ? c.sel : marked || hovered ? c.hover : "transparent"
    border.color: selected && active ? c.frame : "transparent"
    border.width: selected && active ? 2 : 1
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
}
