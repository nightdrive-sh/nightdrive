import QtQuick
import qs
import qs.kit

// A switch at a Settings row's end, with the key that turns it. It shows the setting as it is, not the click.
// Its Toggle.qml is the desktop's, linked into the app's folder as Theme.qml is
Row {
    id: root
    required property QtObject c
    property string cap
    property bool on: false
    signal toggled()
    function act() { toggled() }
    spacing: 10
    KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: root.cap; capSize: 18 }
    Toggle { anchors.verticalCenter: parent.verticalCenter; checked: root.on; onToggled: root.toggled() }
}
