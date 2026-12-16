import QtQuick
import qs

// The bottom panel's two pages (#5299): the picked track's Sound (its synth, kit or instrument) and its Effects, as
// two rows at the panel's left, the sidebar's way a size smaller (PresetList's rows), the shown one filled. Upright
// rather than a segmented switch over the panel: the panel's height is all taken by its lists and knobs, and every
// page starts with a list at its left, so the pages read as the level above it. Effects counts the track's effects,
// so they show from the Sound page too. `e` switches between them (Studio.qml).
Column {
    id: tabs
    required property QtObject c
    property bool effects: false
    property int count: 0
    signal picked(bool effects)
    objectName: "panelTabs"
    spacing: 2
    width: 92

    Repeater {
        model: [{ label: "Sound", fx: false }, { label: "Effects", fx: true }]
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property bool on: modelData.fx === tabs.effects
            objectName: "tab:" + modelData.label
            width: tabs.width
            height: 30
            radius: 7
            color: on ? tabs.c.sel : hover.hovered ? tabs.c.hover : "transparent"
            Text {
                anchors.left: parent.left; anchors.leftMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.label
                font.family: tabs.c.font; font.pixelSize: Theme.size.body
                font.weight: row.on ? Theme.weight.demibold : Theme.weight.normal
                color: row.on ? tabs.c.title : tabs.c.text
            }
            Text {
                visible: row.modelData.fx && tabs.count > 0
                anchors.right: parent.right; anchors.rightMargin: 9
                anchors.verticalCenter: parent.verticalCenter
                text: tabs.count
                font.family: tabs.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
                color: tabs.c.accent
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: tabs.picked(row.modelData.fx) }
        }
    }
}
