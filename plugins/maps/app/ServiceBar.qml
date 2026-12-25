import QtQuick
import qs
import qs.kit

// Over the map while services are searched for: which and how many, only those open now, and the search again once the map
// shows somewhere else
AppFloatCard {
    id: root
    required property QtObject services
    property real room: 500             // the width it may take
    readonly property bool tight: room < 430
    signal zoomAsked()
    signal closed()
    width: row.width + 22; height: 44           // the search's height
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }
    Row {
        id: row
        x: 14; height: parent.height
        spacing: 8
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g(root.services.busy ? "loader-circle" : root.services.kind ? root.services.kind.glyph : ""); font.family: Icons.familyLight; font.pixelSize: 17
            color: root.c.accent
        }
        Text {
            visible: !(root.tight && root.services.moved)
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: 4
            textFormat: Text.PlainText
            text: !root.services.kind ? "" : root.services.kind.label + (root.services.found ? "  ·  " + root.services.places.length : "")
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
        }
        AppButton {
            visible: root.services.moved
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; strong: true; glyph: root.services.tooWide ? "zoom-in" : "search"
            label: root.services.tooWide ? "Zoom in to search" : "Search this area"
            tip: root.services.tooWide ? "The area is too large to search" : "Search what the map shows now"; keys: "a"; tipAlign: "left"
            onClicked: root.zoomAsked()
        }
        AppButton {
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; glyph: root.services.openOnly ? "check" : "clock"; on: root.services.openOnly; tinted: root.services.openOnly
            label: "Open now"; compact: root.tight && root.services.moved
            tip: "Hide those known to be closed"; keys: "⇧O"; tipAlign: "right"
            onClicked: root.services.openOnly = !root.services.openOnly
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; glyph: "x"; tip: "End the search"; keys: "Esc"; tipAlign: "right"
            onClicked: root.closed()
        }
    }
}
