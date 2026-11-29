import QtQuick
import qs
import qs.kit

// The sidebar: the app's name, Needs you and Today, the projects under their heading, and Done at the foot
// (Status.sources). A click picks one; ⌃↑ ⌃↓ and 1–9 do it from the keys (shell.qml). The + by PROJECTS makes a new
// one, a right click on a project offers its menu (ListEdits: Rename, Delete).
Rectangle {
    id: side
    required property var c
    property var sources: []
    property int current: 0
    signal picked(int index)
    signal newList()
    signal menu(int index, Item anchor)

    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55)

    // The name as the other apps have it (the kit's AppTitle: Nightdrive's wordmark, "Mail█"), in the monospace and
    // the theme colour's block cursor, at this sidebar's size
    Text {
        id: name
        x: 28; y: 30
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
        anchors.top: name.bottom; anchors.topMargin: 28
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: 14; anchors.rightMargin: 14
        spacing: 2
        Repeater {
            model: side.sources
            delegate: Column {
                id: entry
                required property var modelData
                required property int index
                width: rows.width
                // The projects' heading before the first list, and a gap before Done
                Text {
                    id: heading
                    visible: entry.modelData.kind === "list" && (entry.index === 0 || side.sources[entry.index - 1].kind !== "list")
                    width: rows.width
                    height: visible ? 40 : 0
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
                        tip: "New project"; keys: "N"; tipAlign: "right"
                        onClicked: side.newList()
                    }
                }
                Item { width: 1; height: entry.modelData.kind === "done" ? 18 : 0 }
                Rectangle {
                    width: rows.width
                    height: 36
                    radius: 8
                    color: entry.index === side.current ? side.c.sel : hover.hovered ? side.c.hover : "transparent"
                    Text {
                        id: glyph
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        text: Icons.g(entry.modelData.glyph)
                        font.family: Icons.familyLight; font.pixelSize: 16
                        color: entry.modelData.kind === "needs" && entry.modelData.count > 0 ? side.c.primary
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
                    HoverHandler { id: hover }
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
