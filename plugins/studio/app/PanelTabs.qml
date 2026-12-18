import QtQuick
import qs
import qs.kit

// The bottom panel's pages (#5299): the picked track's Sound (its synth, kit or instrument) and its Effects, and the
// Mixer, every track's mix (#5322), as tabs over the panel (#5365), the shown one underlined. Over it rather than a
// column at its left since the panel takes the window's whole width: a column would take back the room that gave, and
// the tabs' line also has room for the track's name and its volume and pan (TrackLevel.qml). Effects counts the
// track's effects in a badge, so they show from the Sound page too. `e` switches between Sound and Effects, `x` to the Mixer and
// back (StudioKeys.qml).
Row {
    id: tabs
    required property QtObject c
    property string page: "sound"           // sound, effects or mixer
    property int count: 0
    signal picked(string page)
    objectName: "panelTabs"
    spacing: 22
    height: 34

    Repeater {
        model: [{ label: "Sound", page: "sound" }, { label: "Effects", page: "effects" }, { label: "Mixer", page: "mixer" }]
        delegate: Item {
            id: tab
            required property var modelData
            readonly property bool on: modelData.page === tabs.page
            readonly property bool counted: modelData.page === "effects" && tabs.count > 0
            objectName: "tab:" + modelData.label
            width: label.implicitWidth + (counted ? count.implicitWidth + 6 : 0)
            height: tabs.height
            Text {
                id: label
                anchors.verticalCenter: parent.verticalCenter
                text: tab.modelData.label
                font.family: tabs.c.font; font.pixelSize: Theme.size.text
                font.weight: tab.on ? Theme.weight.demibold : Theme.weight.normal
                color: tab.on || hover.hovered ? tabs.c.title : tabs.c.text
            }
            // The count in a badge (#5425, kit's AppBadge): filled while its tab shows, tinted otherwise
            AppBadge {
                id: count
                visible: tab.counted
                anchors.left: label.right; anchors.leftMargin: 6
                anchors.verticalCenter: label.verticalCenter
                c: tabs.c
                text: tab.counted ? String(tabs.count) : ""
                strong: tab.on
            }
            // The shown page's line under its name
            Rectangle {
                visible: tab.on
                anchors.bottom: parent.bottom
                width: label.implicitWidth; height: 3; radius: 1.5
                color: tabs.c.primary
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: tabs.picked(tab.modelData.page) }
        }
    }
}
