import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// One matter of an open route, a row under its ways (RouteFolds): closed it says how things are, in a few words at its right (value)
// or under its name (sub); a click opens what it has under it. A button of its own goes at its right (items).
AppNavRow {
    id: root
    property string name
    property string value: ""
    property string sub: ""
    property bool open: false
    property string tip: ""             // the chevron's, with its key
    property string keys: ""
    default property alias items: extra.data
    signal turned()                     // a click on it, but not on its button
    onClicked: if (!apart.hovered) turned()
    glyphColor: c.dim
    implicitHeight: sub !== "" ? 50 : 36
    component Line: Text { elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font; font.features: { "tnum": 1 } }
    Column {
        anchors { left: parent.left; leftMargin: 40; right: said.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        spacing: 1
        Line {
            width: parent.width
            text: root.name
            color: root.open || root.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: root.open ? Theme.weight.demibold : Theme.weight.medium
        }
        Line { visible: text !== ""; width: parent.width; text: root.sub; color: root.c.dim; font.pixelSize: Theme.size.small }
    }
    Line {
        id: said
        anchors { right: extra.left; rightMargin: text !== "" && extra.width > 0 ? 8 : 0; verticalCenter: parent.verticalCenter }
        text: root.value
        color: root.c.dim; font.pixelSize: Theme.size.small
    }
    Row {
        id: extra
        anchors { right: chevron.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
        HoverHandler { id: apart }
    }
    Item {
        id: chevron
        anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
        width: 20; height: 20
        Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: Icons.g("chevron-right"); font.family: Icons.family; font.pixelSize: 14
            color: over.hovered ? root.c.text : root.c.faint
            rotation: root.open ? 90 : 0
            Behavior on rotation { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        }
        HoverHandler { id: over }
        Tip { x: parent.width - width; y: parent.height + 8; c: root.c; text: (root.open ? "Close" : "Open") + (root.tip ? " " + root.tip : ""); keys: root.keys; hovered: over.hovered }
    }
}
