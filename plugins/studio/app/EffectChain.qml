import QtQuick
import qs
import "effects.js" as Effects

// A track's effects in the order its sound goes through them (#5299): rows as PresetList's (the picked one filled),
// each with its switch at the right (a dot: lit on, hollow off, the name dimmed with it), and "+ Effect" under them,
// which opens the menu of effects and chains (EffectsPanel.qml). More than fit scroll. A row dragged up or down moves
// that effect in the chain (#5349): a line shows the gap it would land in, and the drop asks for that very place. A
// right click asks for a menu (#5363): an effect's own on a row, else adding one.
Item {
    id: chain
    required property QtObject c
    property var effects: []
    property int current: -1
    signal picked(int j)
    signal toggled(int j)
    signal addAsked(Item from)
    readonly property Item addButton: add      // where + Effect's menu opens from (EffectsPanel.openAdd, #5367)
    signal moved(int from, int to)       // the effect at `from` to index `to`, the others closing up
    signal menuAsked(int j, Item item, point pos)   // a right click: on effect j, or -1 on the empty room (pos in item's)
    objectName: "effectChain"

    readonly property real rowHeight: 30
    readonly property alias addRow: add
    readonly property real gap: 2            // between rows, so a picked one stands apart from its neighbours

    // The drag: the row's index, and the gap it would land in (0 above the first … n under the last), -1 for none.
    // A gap next to the row itself moves nothing, and shows no line.
    property int dragged: -1
    property int slot: -1
    readonly property bool moves: dragged >= 0 && slot >= 0 && slot !== dragged && slot !== dragged + 1
    function over(scenePos) {
        const p = list.contentItem.mapFromItem(null, scenePos.x, scenePos.y)
        const inside = list.mapFromItem(null, scenePos.x, scenePos.y)
        // Let go well beside the list: back where it was
        if (inside.x < -40 || inside.x > list.width + 40) { slot = -1; return }
        slot = Math.max(0, Math.min(effects.length, Math.round(p.y / (rowHeight + gap))))
    }
    function drop() {
        const from = dragged, to = slot > dragged ? slot - 1 : slot
        const go = moves
        dragged = -1; slot = -1
        if (go) chain.moved(from, to)
    }

    ListView {
        id: list
        anchors.top: parent.top
        anchors.left: parent.left; anchors.right: parent.right
        height: Math.min(contentHeight, parent.height - add.height - 6)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        spacing: chain.gap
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
            opacity: chain.dragged === index ? 0.5 : 1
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
            DragHandler {
                // A finger scrolls a chain that doesn't fit; an effect is dragged with it only when all are in sight
                acceptedDevices: list.contentHeight > list.height ? PointerDevice.Mouse | PointerDevice.TouchPad
                                                                  : PointerDevice.AllDevices
                target: null                 // the row stays: the line shows where it goes
                xAxis.enabled: false
                onActiveChanged: {
                    if (active) { chain.dragged = row.index; chain.over(centroid.scenePosition) }
                    else Qt.callLater(chain.drop)
                }
                onCentroidChanged: if (active) chain.over(centroid.scenePosition)
                // Taken away (the window gone, another handler): nothing moves
                onCanceled: { chain.dragged = -1; chain.slot = -1 }
            }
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

    // A right click anywhere on the list: one area over it all, which takes only the right button, so a left click, a
    // drag and the wheel go through to the rows and the list as before. The row under it, or -1 for the empty room.
    MouseArea {
        objectName: "chainMenuArea"
        anchors.fill: parent
        z: 1
        acceptedButtons: Qt.RightButton
        onClicked: m => {
            const p = list.mapFromItem(this, m.x, m.y)
            const j = p.y >= 0 && p.y < list.height ? list.indexAt(p.x + list.contentX, p.y + list.contentY) : -1
            chain.menuAsked(j, this, Qt.point(m.x, m.y))
        }
    }

    // As a right click on row j's middle, or under the rows (-1): for checks and pictures (shell.qml's effectRowMenu)
    function rightClick(j) {
        const y = j >= 0 ? list.y + j * (rowHeight + gap) + rowHeight / 2 - list.contentY : add.y + add.height + 12
        menuAsked(j >= 0 && j < effects.length ? j : -1, chain, Qt.point(40, y))
    }

    // Where the dragged effect would land: a line in the gap, over the list's clip
    Rectangle {
        objectName: "dropLine"
        visible: chain.moves
        x: 4; width: list.width - 8
        height: 2; radius: 1
        y: Math.max(list.y, Math.min(list.y + list.height - height,
               list.y + chain.slot * (chain.rowHeight + chain.gap) - chain.gap / 2 - height / 2 - list.contentY))
        color: chain.c.primary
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
