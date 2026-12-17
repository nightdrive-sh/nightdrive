import QtQuick
import qs
import qs.kit
import "effects.js" as Effects
import "notefx.js" as NoteFx

// The open note-effect group's tab (#5367), after the bottom panel's Sound, Effects and Mixer (PanelTabs.qml): its tile
// as the notes have it, its effects' names and how many notes share it, underlined in its colour while its page shows.
// × closes it (back to the track's Effects), the bin takes the effect off its notes. Shown only while a group is open:
// a note's tile, or f with notes selected, opens one.
Row {
    id: tab
    required property QtObject c
    property var group: null                // { id, effects }
    property int count: 0                   // its notes
    property color tint: c.primary
    signal closed()
    signal removed()
    objectName: "noteFxTab"
    visible: group !== null
    spacing: 7
    height: 34

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 14; height: 14; radius: 3
        color: tab.tint
        Text {
            anchors.centerIn: parent
            text: tab.group ? NoteFx.letter(tab.group.id) : ""
            font.family: tab.c.font; font.pixelSize: 10; font.weight: Font.Bold
            color: "#15121c"
        }
    }
    Item {
        width: name.width; height: parent.height
        Text {
            id: name
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, 220); elide: Text.ElideRight
            text: tab.group ? NoteFx.label(tab.group, t => { const d = Effects.byType(t); return d ? d.name : "" }) : ""
            font.family: tab.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
            color: tab.c.title
        }
        // The shown page's line, as PanelTabs draws it, in the group's colour
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width; height: 3; radius: 1.5
            color: tab.tint
        }
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: tab.count === 1 ? "1 note" : tab.count + " notes"
        font.family: tab.c.font; font.pixelSize: Theme.size.body; color: tab.c.dim
    }
    AppIconButton {
        objectName: "removeNoteFx"
        anchors.verticalCenter: parent.verticalCenter
        c: tab.c; glyph: "trash-2"; tip: "Take this effect off its notes"
        onClicked: tab.removed()
    }
    AppIconButton {
        objectName: "closeNoteFx"
        anchors.verticalCenter: parent.verticalCenter
        c: tab.c; glyph: "x"; tip: "Close (the track's Effects)"
        onClicked: tab.closed()
    }
}
