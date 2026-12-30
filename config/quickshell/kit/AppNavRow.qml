import QtQuick
import QtQuick.Layouts
import qs

// A row of the sidebar: a thin glyph, a name and a count on the right. Picked, its glyph takes the accent and its name the
// title colour in a heavier weight. Anything put inside it (a button that shows under the pointer, a right click's
// TapHandler) lies over the row. Its pointer's colour waits after a key, as AppRow's. Its sizes are Tasks' (#3885):
// 36 px high, 32 in a compact window (AppLook.compact), with the sidebar's sides closer there too.
Rectangle {
    id: root
    required property QtObject c
    property string glyph
    property string label
    property string count: ""
    property color countColor: c.faint
    // The count on a pill of countColor (Tasks' Needs you, #6353), for the one row that asks for the user; none at 0 or "".
    // Its figures stay on the other counts' right edge: the pill reaches past them into the row's margin.
    property bool countPill: false
    readonly property bool pillShown: countPill && countGlyph === "" && count !== "" && count !== "0"
    property string countGlyph: ""      // an icon in the count's place, in its colour (Studio's mute and solo)
    property real countInset: 0         // room right of the count for a mark of the app's own (Studio's hidden eye)
    // Room after the name for a small mark of the app's own (Notes' robot): a long name is cut before it. The mark's left
    // edge goes from labelEnd, where the name as shown ends.
    property real labelInset: 0
    readonly property real labelEnd: labelText.x + labelText.contentWidth
    // A glyph of its own colour (a project's, a calendar's): else the accent when picked, dim when not
    property color glyphColor: selected ? c.accent : c.dim
    // A row of two lines whose first is the name: the glyph's middle at this height, on that line, rather than between the
    // two (Maps' services, #6012). Below 0, the row's own middle.
    property real glyphMiddle: -1
    property bool selected: false
    property bool quiet: false          // a row seldom needed (Tasks' Archived, #5910): its name dim until picked
    property bool dropTarget: false     // something dragged over it would land here
    property bool active: false         // the keyboard is in the sidebar (Tab): the picked row has a frame of the accent
    readonly property bool hovered: hover.hovered && !c.pointerAway
    readonly property alias glyphItem: glyphText    // for a mark drawn in the glyph (Calendar's colour dot)
    // The sidebar's sides (AppNavSection's too)
    readonly property int inset: c.compact ? 8 : 14
    signal clicked()
    signal doubleClicked()      // after clicked: the second tap of the two clicks too
    // Picked, or the keys come to it: its sidebar (AppSidebar) scrolls it into sight
    property bool made: false
    function tellPicked() {
        if (!selected) return
        for (let p = parent; p; p = p.parent) if (p.rowPicked) { p.rowPicked(root, !made); return }
    }
    onSelectedChanged: if (made) tellPicked()
    onActiveChanged: if (made) tellPicked()
    Component.onCompleted: { tellPicked(); made = true }
    Layout.fillWidth: true
    Layout.leftMargin: inset
    Layout.rightMargin: inset
    implicitHeight: c.compact ? 32 : 36
    radius: 8
    color: selected ? c.sel : hovered || dropTarget ? c.hover : "transparent"
    // Tab's frame, as AppRow's: the list beside it shows its row only marked meanwhile
    border.color: dropTarget ? c.primary : selected && active ? c.frame : "transparent"
    border.width: selected && active && !dropTarget ? 2 : 1
    // The row ↓ ↑ j k pick, as AppRow's (a list of these: Story's tree; AppLook.stepFrom, #4155)
    HoverHandler {
        id: hover
        cursorShape: Qt.PointingHandCursor
        onPointChanged: if (hovered) root.c.hoverRow(root, point.scenePosition)
        onHoveredChanged: if (hovered) root.c.hoverRow(root, point.scenePosition)
    }
    TapHandler { onTapped: root.clicked(); onDoubleTapped: root.doubleClicked() }
    Text {
        id: glyphText
        textFormat: Text.PlainText
        x: 12; anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.glyphMiddle < 0 ? 0 : Math.round(root.glyphMiddle - root.height / 2)
        text: Icons.g(root.glyph); font.family: Icons.familyLight; font.pixelSize: 16
        color: root.glyphColor
    }
    // A long name in a narrow sidebar gives way to the count (cut short with …), never under it. Plain text: the name
    // can be data (a mail folder's, an address book's), which Qt would read as HTML if it held a tag.
    Text {
        id: labelText
        textFormat: Text.PlainText
        anchors.left: glyphText.right; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
        anchors.right: countText.left; anchors.rightMargin: (root.count === "" && root.countGlyph === "" ? 0 : 8) + (root.pillShown ? 8 : 0) + root.labelInset
        elide: Text.ElideRight
        text: root.label; font.family: root.c.font; font.pixelSize: Theme.size.text
        font.weight: root.selected ? Theme.weight.demibold : Theme.weight.normal
        color: root.selected ? root.c.title : root.quiet ? root.c.dim : root.c.text
    }
    Rectangle {
        visible: root.pillShown
        anchors.horizontalCenter: countText.horizontalCenter; anchors.verticalCenter: parent.verticalCenter
        anchors.alignWhenCentered: false
        width: countText.width + 16; height: 18; radius: height / 2
        color: root.countColor
    }
    Text {
        id: countText
        textFormat: Text.PlainText
        anchors.right: parent.right; anchors.rightMargin: 12 + root.countInset; anchors.verticalCenter: parent.verticalCenter
        // In the pill the figures' own middle is on its middle: they sit half a pixel high in their line, and rounding to a
        // whole pixel added another half
        anchors.alignWhenCentered: !root.pillShown
        anchors.verticalCenterOffset: root.pillShown ? 0.5 : 0
        text: root.countGlyph !== "" ? Icons.g(root.countGlyph) : root.count
        font.family: root.countGlyph !== "" ? Icons.familyLight : root.c.font
        font.pixelSize: root.countGlyph !== "" ? 15 : Theme.size.small
        font.features: { "tnum": 1 }        // figures of one width, so counts line up down the column
        font.weight: root.pillShown ? Theme.weight.bold : Font.Normal
        color: root.pillShown ? root.c.solid : root.countColor
    }
}
