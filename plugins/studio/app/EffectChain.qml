import QtQuick
import qs
import "effects.js" as Effects

// A track's effects in the order its sound goes through them (#5299): rows as PresetList's (the picked one filled),
// each with its switch at the right (a dot: lit on, hollow off, the name dimmed with it), and "+ Effect" under them,
// which opens the menu of effects and chains (EffectsPanel.qml). More than fit scroll.
Item {
    id: chain
    required property QtObject c
    property var effects: []
    property int current: -1
    signal picked(int j)
    signal toggled(int j)
    signal addAsked(Item from)
    objectName: "effectChain"

    readonly property real rowHeight: 30
    readonly property alias addRow: add

    ListView {
        id: list
        anchors.top: parent.top
        anchors.left: parent.left; anchors.right: parent.right
        height: Math.min(contentHeight, parent.height - add.height - 6)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: chain.effects
        currentIndex: chain.current
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: Rectangle {
            id: row
            required property var modelData
            required property int index
            readonly property bool on: index === chain.current
            readonly property var def: Effects.byType(modelData.type)
            width: list.width
            height: chain.rowHeight
            radius: 7
            color: on ? chain.c.sel : hover.hovered ? chain.c.hover : "transparent"
            Text {
                anchors.left: parent.left; anchors.leftMargin: 10
                anchors.right: power.left; anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                // An effect of a newer Studio's, which this one doesn't play: its type, kept in the song as it is
                text: row.def ? row.def.name : row.modelData.type
                font.family: chain.c.font; font.pixelSize: Theme.size.body
                font.weight: row.on ? Theme.weight.demibold : Theme.weight.normal
                font.strikeout: !row.def
                color: !row.modelData.on || !row.def ? chain.c.faint : row.on ? chain.c.title : chain.c.text
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: chain.picked(row.index) }
            // On or off: a lit dot or a hollow ring, a click away, without picking the row
            Item {
                id: power
                objectName: "power:" + row.index
                anchors.right: parent.right; anchors.rightMargin: 4
                anchors.verticalCenter: parent.verticalCenter
                width: 24; height: 24
                Rectangle {
                    anchors.centerIn: parent
                    width: 10; height: 10; radius: 5
                    color: row.modelData.on ? chain.c.primary : "transparent"
                    border.width: row.modelData.on ? 0 : 1.5
                    border.color: powerHover.hovered ? chain.c.text : chain.c.dim
                }
                HoverHandler { id: powerHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: chain.toggled(row.index) }
            }
        }
    }

    Rectangle {
        id: add
        objectName: "addEffect"
        anchors.top: list.bottom; anchors.topMargin: chain.effects.length ? 6 : 0
        width: parent.width
        height: chain.rowHeight
        radius: 7
        color: addHover.hovered ? chain.c.hover : "transparent"
        border.color: chain.c.line
        Text {
            anchors.left: parent.left; anchors.leftMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            text: "+  Effect"
            font.family: chain.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: addHover.hovered ? chain.c.title : chain.c.accent
        }
        HoverHandler { id: addHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: chain.addAsked(add) }
    }
}
