import QtQuick

// A slider's row in a menu: the icon, the slider and its value as text (Sound's volume and microphone, Display's
// brightness, Headphones' volume limit).
//   icon, iconColor, value 0..1, onMoved(v); dimmed and level as Slider's
//   text: the percent unless given
//   onIconClicked with iconClicks: true (the speaker mutes)
//   onReleased: the slider let go; pressed while it is held, when a poll mustn't move it
Row {
    id: r
    property string icon: ""
    property color iconColor: Theme.text
    property bool iconClicks: false
    property real value: 0
    property bool dimmed: false
    property real level: -1
    property string text: Math.round(value * 100) + "%"
    readonly property alias pressed: slider.pressed
    signal moved(real v)
    signal released()
    signal iconClicked()

    width: parent ? parent.width : 300
    spacing: 12
    Text {
        id: glyph
        width: 22
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignHCenter
        text: Icons.g(r.icon)
        color: r.iconColor
        font { family: Icons.family; pixelSize: 18 }
        MouseArea { visible: r.iconClicks; cursorShape: Qt.PointingHandCursor; anchors { fill: parent; margins: -6 } onClicked: r.iconClicked() }
    }
    Slider {
        id: slider
        width: r.width - glyph.width - amount.width - 2 * r.spacing
        anchors.verticalCenter: parent.verticalCenter
        value: r.value
        dimmed: r.dimmed
        level: r.level
        onMoved: v => r.moved(v)
        onPressedChanged: if (!pressed) r.released()
    }
    Text {
        id: amount
        width: 44
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignRight
        text: r.text
        color: Theme.text
        font { family: Theme.font; pixelSize: Theme.size.body }
    }
}
