import QtQuick
import qs
import qs.kit

// The window's two views, "Installed · Library" (#4453), as a console's home has its tabs: each name with its count, the
// picked one bright and underlined. Its sizes follow the window (k), as the covers' do, so they read from the sofa full
// screen too. In the controller's mode LB and RB stand at its ends, the buttons that switch them (the keyboard's Tab and
// ⇧Tab are in the README). picked(i) on a click: the window switches the view itself.
Row {
    id: tabs
    required property QtObject c
    property var options: []          // [{ label, count }]
    property int current: 0
    property real k: 1
    property bool tv: false
    signal picked(int i)

    spacing: Math.round(28 * k)

    KeyCap {
        visible: tabs.tv
        anchors.verticalCenter: parent.verticalCenter
        c: tabs.c; keys: "LB"; capSize: Math.round(22 * tabs.k)
    }
    Repeater {
        model: tabs.options
        Item {
            id: tab
            required property var modelData
            required property int index
            readonly property bool picked: index === tabs.current
            width: words.implicitWidth
            height: words.implicitHeight + Math.round(10 * tabs.k)
            Row {
                id: words
                spacing: Math.round(8 * tabs.k)
                Text {
                    text: tab.modelData.label
                    color: tab.picked || hover.hovered ? tabs.c.title : tabs.c.dim
                    font { family: tabs.c.font; pixelSize: Theme.px(15 * tabs.k); weight: tab.picked ? Theme.weight.demibold : Theme.weight.normal }
                }
                Text {
                    anchors.baseline: parent.children[0].baseline
                    text: tab.modelData.count
                    color: tabs.c.dim
                    font { family: tabs.c.font; pixelSize: Theme.px(12 * tabs.k) }
                }
            }
            // The picked one's line under it, in the theme's colour as the picked cover's frame
            Rectangle {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: Math.max(2, Math.round(3 * tabs.k)); radius: height / 2
                color: tabs.c.primary
                opacity: tab.picked ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: tabs.picked(tab.index) }
        }
    }
    KeyCap {
        visible: tabs.tv
        anchors.verticalCenter: parent.verticalCenter
        c: tabs.c; keys: "RB"; capSize: Math.round(22 * tabs.k)
    }
}
