import QtQuick
import qs
import qs.kit

// The sidebar: the app's name, Needs you, Running (#3899) and Today, the projects under their heading, and Done at the foot
// (Status.sources). A click picks one; ⌃↑ ⌃↓ and 1–9 do it from the keys (shell.qml). The + by PROJECTS makes a new
// one, a right click on a project offers its menu (ListEdits: Rename, Delete).
Rectangle {
    id: side
    required property var c
    property var sources: []
    property int current: 0
    property bool active: false       // the keys are in the sidebar (Tab): the picked row has the kit's frame (AppNavRow)
    property int dropIndex: -1        // a project a dragged task would go to (TaskDrag): AppNavRow's dropTarget look
    // The row under a point of the window, if take(index) says it would take the drop; else -1
    function dropAt(scenePos, take) {
        if (!visible) return -1
        for (let i = 0; i < repeater.count; i++) {
            const box = repeater.itemAt(i) ? repeater.itemAt(i).box : null
            if (!box) continue
            const p = box.mapFromItem(null, scenePos.x, scenePos.y)
            if (p.x >= 0 && p.y >= 0 && p.x < box.width && p.y < box.height) return take(i) ? i : -1
        }
        return -1
    }
    signal picked(int index)
    signal newList()
    signal menu(int index, Item anchor)

    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55)

    // The name as the other apps have it (the kit's AppTitle: Nightdrive's wordmark, "Mail█"), in the monospace and
    // the theme colour's block cursor, at this sidebar's size
    Text {
        id: name
        x: side.c.compact ? 24 : 28; y: side.c.top - (side.c.compact ? 0 : 2)     // a big window: 2 px higher (Jari)
        text: "Tasks"
        font.family: side.c.mono
        font.pixelSize: 17
        font.weight: Font.Bold
        font.letterSpacing: -0.8        // the monospace's wide cells drawn a little closer at this size
        color: side.c.title
    }
    Rectangle {
        id: cursor
        anchors.left: name.right; anchors.leftMargin: Math.round(name.font.pixelSize / 4)
        anchors.verticalCenter: name.verticalCenter
        width: Math.round(name.font.pixelSize * 7 / 13); height: Math.round(name.font.pixelSize * 14 / 13)
        color: side.c.primary
    }

    Column {
        id: rows
        anchors.top: name.bottom; anchors.topMargin: side.c.compact ? 18 : 28
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: side.c.compact ? 8 : 14; anchors.rightMargin: side.c.compact ? 8 : 14
        spacing: 2
        Repeater {
            id: repeater
            model: side.sources
            delegate: Column {
                id: entry
                required property var modelData
                required property int index
                readonly property Item box: rowBox
                width: rows.width
                // The projects' heading before the first list, and a gap before Done
                Text {
                    id: heading
                    visible: entry.modelData.kind === "list" && (entry.index === 0 || side.sources[entry.index - 1].kind !== "list")
                    width: rows.width
                    height: visible ? (side.c.compact ? 37 : 40) : 0      // compact: 5 px more over it than 32 (Jari, #3881)
                    leftPadding: 14
                    verticalAlignment: Text.AlignBottom
                    bottomPadding: 8
                    text: "PROJECTS"
                    font.family: side.c.font; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 1.1
                    color: side.c.faint
                    AppIconButton {
                        anchors.right: parent.right; anchors.rightMargin: 4
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 2
                        c: side.c; glyph: "plus"; glyphSize: 14
                        tip: "New project"; keys: "⇧N"; tipAlign: "right"
                        onClicked: side.newList()
                    }
                }
                Item { width: 1; height: entry.modelData.kind === "done" ? (side.c.compact ? 12 : 18) : 0 }
                Rectangle {
                    id: rowBox
                    width: rows.width
                    height: side.c.compact ? 32 : 36
                    radius: 8
                    // AppNavRow's colours and frame: the pointer's colour waits after a key (c.pointerAway)
                    readonly property bool picked: entry.index === side.current
                    readonly property bool dropTarget: entry.index === side.dropIndex
                    color: picked ? side.c.sel : (hover.hovered && !side.c.pointerAway) || dropTarget ? side.c.hover : "transparent"
                    border.color: dropTarget ? side.c.primary : picked && side.active ? side.c.frame : "transparent"
                    border.width: picked && side.active && !dropTarget ? 2 : 1
                    Text {
                        id: glyph
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        text: Icons.g(entry.modelData.glyph)
                        font.family: Icons.familyLight; font.pixelSize: 16
                        // A project's own colour (#3882), picked or not: it tells the projects apart at a glance
                        color: entry.modelData.tint ? entry.modelData.tint
                             : entry.modelData.kind === "needs" && entry.modelData.count > 0 ? side.c.primary
                             : entry.index === side.current ? side.c.accent : side.c.dim
                    }
                    Text {
                        anchors.left: glyph.right; anchors.leftMargin: 12
                        anchors.right: count.left; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        text: entry.modelData.name
                        elide: Text.ElideRight
                        font.family: side.c.font; font.pixelSize: 14
                        font.weight: entry.index === side.current ? Font.DemiBold : Font.Normal
                        color: entry.index === side.current ? side.c.title : side.c.text
                    }
                    Text {
                        id: count
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: entry.modelData.count === 0 ? "" : entry.modelData.count
                        font.family: side.c.font; font.pixelSize: 12
                        font.features: { "tnum": 1 }
                        color: entry.modelData.kind === "needs" ? side.c.primary : side.c.faint
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: side.picked(entry.index) }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        enabled: entry.modelData.kind === "list"
                        onTapped: side.menu(entry.index, parent)
                    }
                }
            }
        }
    }
}
