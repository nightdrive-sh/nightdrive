import QtQuick
import qs
import qs.kit

// The Master's tab (#5382), after the bottom panel's Sound, Effects and Mixer (PanelTabs.qml), while the Effects page
// shows the master's chain, the effects the whole mix goes through: its name underlined as a shown page's, and × back
// to the Mixer, where its column opened it. Shown only while that page is.
Row {
    id: tab
    required property QtObject c
    property bool shown: false
    // A narrow window leaves out the words beside the name, for the picked track's volume and pan at the right (#5427)
    property bool narrow: false
    signal closed()
    objectName: "masterTab"
    visible: shown
    spacing: 7
    height: 34

    Item {
        width: name.width; height: parent.height
        Text {
            id: name
            anchors.verticalCenter: parent.verticalCenter
            text: "Master"
            font.family: tab.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
            color: tab.c.title
        }
        // The shown page's line, as PanelTabs draws it
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width; height: 3; radius: 1.5
            color: tab.c.primary
        }
    }
    Text {
        visible: !tab.narrow
        anchors.verticalCenter: parent.verticalCenter
        text: "the whole mix, before the limiter"
        font.family: tab.c.font; font.pixelSize: Theme.size.body; color: tab.c.dim
    }
    AppIconButton {
        objectName: "closeMaster"
        anchors.verticalCenter: parent.verticalCenter
        c: tab.c; glyph: "x"; tip: "Close (the Mixer)"
        onClicked: tab.closed()
    }
}
