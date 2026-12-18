import QtQuick

// A menu's button (Open …, Disconnect, Settings…): a round-ended pill with a soft wash of the theme colour, the icon and
// the label in its middle, as Ferry's Send Clipboard. Every menu's buttons are these (plugins/README.md › The menu).
//   icon, label, onClicked
//   usable: false dims it and takes no clicks (Send while nothing can be sent)
//   busy: animated dots after the label (Disconnecting…)
//   danger: red (Click again to forget)
//   gap: more room above it than the menu's spacing, so it stands apart from the rows over it
//   size: the pill's height (28 for a small one under a row: Tailscale's Terminal); contentWidth: its icon and label's,
//   for a pill as wide as its text (its trail's room too)
//   trailIcon, trailLabel, onTrailClicked: a second, small button at the pill's right end ("Screen ✕": the name brings
//   the window forward, ✕ ends it, #5402), with its own hover and its own keyboard stop (trailLabel names it there)
// Keyboard navigation (⌘⇧Space) comes with it.
Item {
    id: b
    property string icon: ""
    property string label: ""
    property bool usable: true
    property bool busy: false
    property bool danger: false
    property int gap: 0
    property int size: 36
    property string trailIcon: ""
    property string trailLabel: ""
    // The trail's room at the right end: its circle and a margin; the label's padding reaches 8 px under it
    readonly property real trailSpace: trailIcon !== "" ? trail.width + 3 - 8 : 0
    readonly property real contentWidth: content.implicitWidth + trailSpace
    property bool navSelected: false
    readonly property bool navEnabled: visible && usable
    function navActivate() { b.clicked() }
    function trailNavActivate() { b.trailClicked() }   // a key on the trail; an instance may override it as navActivate
    signal clicked()
    signal trailClicked()

    width: parent ? parent.width : 300
    height: visible ? gap + size : 0

    readonly property color fg: danger ? Theme.danger : Theme.accent

    Rectangle {
        y: b.gap
        width: parent.width
        height: b.size
        radius: b.size / 2
        color: area.containsMouse && !MenuPointer.pointerAway && b.usable ? Qt.lighter(Theme.sel, 1.3) : Theme.sel   // under the mouse just brighter
        border { width: 1; color: b.navSelected ? Theme.primary : b.danger ? Theme.danger : Theme.border }
        opacity: b.usable ? 1 : 0.4
        // The label's part: the whole pill, less the trail's room
        Item {
            id: main
            width: parent.width - b.trailSpace
            height: parent.height
        }
        Row {
            id: content
            anchors.centerIn: main
            spacing: 9
            Text {
                visible: b.icon !== ""
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(b.icon)
                color: b.fg
                font { family: Icons.family; pixelSize: 16 }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: b.label
                textFormat: Text.PlainText   // may hold a device's name (Ferry's "Sent to …"): never markup
                color: b.fg
                font { family: Theme.font; pixelSize: Theme.size.body; weight: Theme.weight.medium }
            }
            BusyDots {
                visible: b.busy
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        MouseArea {
            id: area
            anchors.fill: main
            enabled: b.usable
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: b.clicked()
        }
        // The trail: as tall as the pill, so the keys find it on the same line as the pill (shell.qml's navRows sorts
        // by y), its circle drawn inside
        Item {
            id: trail
            visible: b.trailIcon !== ""
            anchors { right: parent.right; rightMargin: 3 }
            width: b.size - 6
            height: parent.height
            property bool navSelected: false
            readonly property bool navEnabled: b.navEnabled && visible
            readonly property string label: b.trailLabel   // `menu navkey` names it
            function navActivate() { b.trailNavActivate() }
            readonly property bool lit: trailArea.containsMouse && !MenuPointer.pointerAway && b.usable || navSelected
            Rectangle {
                anchors.centerIn: parent
                width: parent.width; height: width; radius: width / 2
                color: trail.lit ? Qt.lighter(Theme.sel, 1.6) : "transparent"
                border { width: 1; color: trail.navSelected ? Theme.primary : "transparent" }
            }
            Text {
                anchors.centerIn: parent
                text: Icons.g(b.trailIcon)
                color: b.fg
                font { family: Icons.family; pixelSize: 14 }
            }
            MouseArea {
                id: trailArea
                anchors.fill: parent
                enabled: b.usable
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: b.trailClicked()
            }
        }
    }
}
