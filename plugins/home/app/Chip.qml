import QtQuick
import qs
import qs.kit
import "Blocks.js" as Blocks
import "Chips.js" as Chips
import "Page.js" as Page

// A chip of the row under a page's title (#5128): an icon and a value, in the theme's caution colour when it needs a look
// (Chips.cares). It only shows: a click picks it, and nothing in it acts on the house; its lock's or door's tile does that.
Rectangle {
    id: root
    required property Item page          // RoomPage
    required property var chip
    readonly property QtObject c: page.c
    readonly property QtObject store: page.store
    readonly property string key: Page.chipKey(chip)
    readonly property Item face: this
    readonly property var part: null     // nothing the keys could do (RoomPage.partOf)
    readonly property bool known: Chips.known(store.chipDomains, chip)
    readonly property var thing: known ? store.things.states[chip.entity] || null : null
    readonly property bool missing: known && !!store.gone[chip.entity]
    readonly property bool cares: known && !missing && Chips.cares(thing)
    readonly property bool quiet: !known || missing || Chips.silent(thing)
    readonly property bool selected: page.active && page.key === key
    readonly property string said: typeof chip.name === "string" ? chip.name : ""
    readonly property string fullName: known ? store.nameOf(page.room, { id: chip.entity, name: said }) : said || String(chip.entity || "A chip")
    readonly property string value: !known ? "Needs a newer Home" : missing ? "Not found" : Chips.value(thing)
    // What a drag of it shows by the pointer (BlockDrag)
    readonly property string glyph: !known ? "circle-help" : chip.glyph || Chips.glyph(missing ? null : thing, chip.entity.split(".")[0])
    readonly property color glyphColor: cares ? Theme.caution : quiet ? c.faint : c.dim
    readonly property string label: fullName
    property real most: 320              // the page's width: a long reading is cut
    readonly property bool hovered: hover.hovered && !c.pointerAway

    opacity: page.lifted === key ? 0.35 : 1
    implicitWidth: Math.min(most, words.x + words.implicitWidth + 12)
    width: implicitWidth
    height: 30
    radius: height / 2
    color: selected || hovered ? c.rowFill(false, selected, false, hovered, true)
         : cares ? Qt.tint(c.raised, Qt.rgba(Theme.caution.r, Theme.caution.g, Theme.caution.b, 0.14)) : c.raised
    border.width: selected && c.rowFramed(selected, true) ? 2 : 1
    border.color: selected && c.rowFramed(selected, true) ? c.frame
                : cares ? Qt.rgba(Theme.caution.r, Theme.caution.g, Theme.caution.b, 0.45) : "transparent"

    Text {
        id: mark
        x: 11
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: Icons.g(root.glyph)
        font.family: Icons.familyLight; font.pixelSize: 15
        color: root.glyphColor
    }
    Row {
        id: words
        x: mark.x + mark.width + 7
        anchors.verticalCenter: parent.verticalCenter
        spacing: 6
        readonly property real room: root.most - x - 12
        Text {
            id: nameText
            visible: text !== ""
            width: Math.min(implicitWidth, words.room * 0.55)
            textFormat: Text.PlainText
            text: root.said
            elide: Text.ElideRight
            color: root.quiet ? root.c.faint : root.c.dim
            font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Text {
            width: Math.min(implicitWidth, words.room - (nameText.visible ? nameText.width + words.spacing : 0))
            textFormat: Text.PlainText
            text: root.value
            elide: Text.ElideRight
            color: root.cares ? Theme.caution : root.quiet ? root.c.faint : root.c.text
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            font.features: { "tnum": 1 }
        }
    }

    HoverHandler { id: hover }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: e => {
            root.page.picked(root.key)
            if (e.button === Qt.RightButton) root.page.menuAsked(mapToItem(null, e.x, e.y))
        }
        // In the MouseArea, as a block's (BlockFrame): a drag is never a click, and a finger scrolls the page
        DragHandler {
            target: null
            acceptedButtons: Qt.LeftButton
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            cursorShape: Qt.ClosedHandCursor
            onActiveChanged: root.page.carried(root.key, active ? "start" : "drop", centroid.scenePosition)
            onCentroidChanged: if (active) root.page.carried(root.key, "over", centroid.scenePosition)
            onCanceled: root.page.carried(root.key, "cancel", centroid.scenePosition)
        }
    }
    Tip {
        c: root.c
        x: (parent.width - width) / 2; y: parent.height + 6
        text: root.missing ? root.fullName + " · Not in Home Assistant" : root.fullName
        maxWidth: 360
        hovered: root.hovered && root.page.lifted === ""
    }
    Component.onCompleted: page.placed[key] = root
    Component.onDestruction: if (page.placed[key] === root) delete page.placed[key]
}
