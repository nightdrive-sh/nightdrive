import QtQuick
import qs
import qs.kit

// One light of a room: its bulb (yellow while on), its name, a slider for a dimmable one and its percentage, or On /
// Off for one that only switches. A click on the bulb or the name switches it; one Home Assistant can't reach, or has
// no more, says so and takes nothing.
AppRow {
    id: row
    required property var entry          // the room's { id, name? }
    required property string label       // the name shown (Store.nameOf)
    required property var light          // the watch's state, or null before it comes
    property bool missing: false         // Home Assistant has no such light
    signal toggled()
    signal dimmed(real pct)
    signal clicked()
    readonly property bool reachable: !!light && light.state !== "unavailable" && !missing
    readonly property bool on: reachable && light.on
    readonly property bool narrow: width < 420
    readonly property int sliderMax: 360
    height: 52

    Text {
        id: bulb
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(row.on ? "lightbulb" : "lightbulb-off")
        font.family: Icons.familyLight
        font.pixelSize: 18
        color: row.on ? Theme.caution : row.c.faint
        Behavior on color { ColorAnimation { duration: 160 } }
    }
    Column {
        id: names
        anchors.left: bulb.right; anchors.leftMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        width: row.narrow ? parent.width - x - pct.width - 2 * row.c.rowPad : Math.min(220, parent.width * 0.32)
        Text {
            width: parent.width
            text: row.label
            elide: Text.ElideRight
            color: row.reachable ? row.c.text : row.c.dim
            font.family: row.c.font
            font.pixelSize: Theme.size.body
            font.weight: Theme.weight.medium
        }
        Text {
            width: parent.width
            visible: text !== ""
            text: row.missing ? "Not in Home Assistant" : !row.light ? "" : row.light.state === "unavailable" ? "Unavailable" : ""
            elide: Text.ElideRight
            color: row.c.faint
            font.family: row.c.font
            font.pixelSize: Theme.size.small
        }
    }
    MouseArea {
        anchors.left: parent.left; anchors.right: names.right
        anchors.top: parent.top; anchors.bottom: parent.bottom
        enabled: row.reachable
        cursorShape: Qt.PointingHandCursor
        onClicked: { row.clicked(); row.toggled() }
    }
    Brightness {
        id: slider
        visible: !row.narrow && row.reachable && row.light.dimmable
        // Right next to its percentage, at most sliderMax wide: a long track in a wide window is a long way for the pointer
        anchors.right: pct.left; anchors.rightMargin: 16
        width: Math.min(row.sliderMax, pct.x - 16 - names.x - names.width - 20)
        anchors.verticalCenter: parent.verticalCenter
        c: row.c
        value: row.on ? row.light.bright : 0
        onChosen: p => { row.clicked(); row.dimmed(p) }
    }
    Text {
        id: pct
        anchors.right: parent.right; anchors.rightMargin: row.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        width: 44
        horizontalAlignment: Text.AlignRight
        visible: row.reachable
        text: !row.reachable ? "" : !row.on ? "Off" : row.light.dimmable ? Math.round(row.light.bright * 100) + " %" : "On"
        color: row.on ? row.c.text : row.c.faint
        font.family: row.c.font
        font.pixelSize: Theme.size.small
        font.features: { "tnum": 1 }
    }
}
