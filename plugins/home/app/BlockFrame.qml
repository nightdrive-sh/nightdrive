import QtQuick
import qs
import qs.kit

// What every block is drawn in (#5068), as a row or, in a section shown as cards, as a card: its glyph, its name, a word
// on its state and the block's own controls (the default content, a Row at the right). A row has the value at its right
// end; a card has the controls at its top beside the glyph, the name and the state under them. A click on the glyph or
// the name is pressed(), what ⏎ does; a right click asks for the block's menu.
// A control that fills the room it gets (a slider) takes controlsWidth and says so with stretch: in a narrow row it
// goes under the name on a line of its own (below), so a page works from 320 px up.
AppRow {
    id: root
    property bool card: false
    // A row on a page with cards (#5099, #5126) has their ground: without it, it stood bare between them
    property bool grounded: false
    property string glyph
    property color glyphColor: c.dim
    property string label
    property string value: ""            // the state in a word or a number
    property string note: ""             // what else there is to say, under the name ("Unavailable", "20.6° · Heating")
    property bool usable: true           // false: Home Assistant doesn't reach it, or has it no more: it takes nothing
    property bool pressable: usable
    property bool lit: false             // on: a card's ground and its value stand out
    property bool busy: false            // something is on its way to it
    property bool stretch: false         // a control fills controlsWidth
    property int indent: 0               // a group's light is set in under it
    default property alias controls: slot.data
    signal pressed()
    signal clicked()
    signal menuAsked(point at)           // a right click, where in the window: the menu opens there
    property bool movable: true          // a drag moves it (BlockDrag, #5095); a light opened under its group isn't
    signal carried(string phase, point at)   // "start", "over", "drop", "cancel": a drag of it, and where in the window
    readonly property bool narrow: !card && width < 420
    readonly property bool below: narrow && stretch
    readonly property int side: card ? 14 : c.rowPad + indent
    readonly property int valueRoom: 44            // the values line up at the rows' right end, "100 %" in it
    readonly property real controlsWidth: card ? width - side - 20 - 10 - 12
        : below ? width - names.x - c.rowPad : Math.max(0, valueText.x - 16 - names.x - names.width - 20)
    implicitHeight: card ? 104 : below ? 80 : 52
    height: implicitHeight
    // A card has a ground of its own; picked shows on it only while the keys are there, so it keeps saying what is on
    property bool warm: lit              // the ground of a card that is on; a reading or an open blind isn't
    // A card's, as its frame, only while the keys are in use: a click on the page's free space took the frame away and
    // left the card lit as if picked by hand (c.keyboard, AppPointer, #5099)
    readonly property bool highlighted: hovered || (selected && (!card || active && c.keyboard))
    // A slider's or a switch's track on this ground: the window's line colour is bluish, and on the highlight, which is
    // the theme's colour, it was a dark foreign stripe (#5090)
    readonly property color track: highlighted ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.3) : c.line
    color: !(card || grounded) || highlighted ? fill : warm ? Qt.tint(c.raised, Qt.rgba(Theme.caution.r, Theme.caution.g, Theme.caution.b, 0.14)) : c.raised
    Behavior on height { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        // Both buttons here: a TapHandler for the right one under this area never had it, and the right click came as a
        // left one's click, switching the light instead of opening the menu (#5099)
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        // The whole card; of a row, what is left of its controls. The right button: the block's menu, at the pointer
        onClicked: e => {
            root.clicked()
            if (e.button === Qt.RightButton) root.menuAsked(mapToItem(null, e.x, e.y))
            else if (root.pressable && (root.card || e.x < names.x + names.width)) root.pressed()
        }
        // In the MouseArea, which would keep the press from a handler behind it: past the drag's threshold this takes the
        // press over, so a drag is never a click. A slider keeps its own drags, and a finger scrolls the page
        DragHandler {
            target: null
            enabled: root.movable
            acceptedButtons: Qt.LeftButton
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            cursorShape: Qt.ClosedHandCursor
            onActiveChanged: root.carried(active ? "start" : "drop", centroid.scenePosition)
            onCentroidChanged: if (active) root.carried("over", centroid.scenePosition)
            onCanceled: root.carried("cancel", centroid.scenePosition)
        }
    }
    Text {
        id: mark
        x: root.side
        y: root.card ? 16 : (52 - height) / 2
        textFormat: Text.PlainText
        text: Icons.g(root.glyph)
        font.family: Icons.familyLight
        font.pixelSize: root.card ? 20 : 18
        color: root.usable ? root.glyphColor : root.c.faint
        opacity: root.busy ? 0.45 : 1
        Behavior on color { ColorAnimation { duration: 160 } }
        Behavior on opacity { NumberAnimation { duration: 160 } }
    }
    Column {
        id: names
        x: root.card ? root.side : mark.x + 30
        y: root.card ? root.height - height - 12 : (52 - height) / 2
        width: root.card ? root.width - 2 * root.side
             : root.stretch && !root.below ? Math.min(220, root.width * 0.32)
             : Math.max(0, valueText.x - x - 10 - (root.below || !slot.width ? 0 : slot.width + 14))
        spacing: 1
        Text {
            width: parent.width
            textFormat: Text.PlainText
            text: root.label
            elide: Text.ElideRight
            color: root.usable ? root.c.text : root.c.dim
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        }
        Text {
            width: parent.width
            visible: text !== ""
            textFormat: Text.PlainText
            text: root.note || (root.card ? root.value : "")
            elide: Text.ElideRight
            color: root.card && root.lit ? root.c.text : root.c.faint
            font.family: root.c.font; font.pixelSize: Theme.size.small
            font.features: { "tnum": 1 }
        }
    }
    Row {
        id: slot
        spacing: 4
        enabled: root.usable
        visible: root.usable
        x: root.card ? root.width - width - 12 : root.below ? names.x : valueText.x - 16 - width + (valueText.width ? 0 : 16)
        y: root.card ? 26 - height / 2 : root.below ? 60 - height / 2 : (52 - height) / 2
    }
    // The room is the Item's: a Text as wide as its own words would go round in its binding
    Item {
        id: valueText
        x: root.width - root.c.rowPad - width
        width: root.card || !root.value ? 0 : Math.max(root.valueRoom, words.implicitWidth)
        height: 52
        visible: !root.card
        Text {
            id: words
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: root.value
            color: root.lit ? root.c.text : root.c.faint
            font.family: root.c.font; font.pixelSize: Theme.size.small
            font.features: { "tnum": 1 }
        }
    }
}
