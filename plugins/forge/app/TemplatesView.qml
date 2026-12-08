import QtQuick
import qs
import qs.kit

// The templates (#4586): shapes made from a few fields, without a CAD program. One opens on its page (TemplatePage).
Item {
    id: view
    required property QtObject c
    required property var app               // the window: openTemplate(), inSidebar
    required property var form              // Form.qml
    readonly property alias list: list
    property int index: 0
    function pickAt(i) { index = Math.max(0, Math.min(form.templates.length - 1, i)) }
    function openPicked() { if (form.templates[index]) app.openTemplate(form.templates[index].id, null) }

    AppPageHeader {
        id: head
        width: parent.width
        c: view.c
        title: "Templates"
        subtitle: "Pick one, type its text and sizes, and print it"
    }
    AppNote {
        id: missing
        anchors.top: head.bottom; anchors.topMargin: 12
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: view.c.pad + 16; anchors.rightMargin: view.c.pad + 16
        c: view.c
        text: view.form.ready ? "" : "OpenSCAD makes these models, and it isn't installed: sudo dnf install openscad"
        onDismissed: view.form.ready = true         // until the templates are read again
    }
    ListView {
        id: list
        TouchScroll { view: list }
        anchors.top: missing.visible ? missing.bottom : head.bottom; anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: view.c.pad; anchors.rightMargin: view.c.pad
        clip: true
        spacing: 2
        bottomMargin: 12
        model: view.form.templates
        currentIndex: view.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            c: view.c
            implicitHeight: 64
            selected: index === view.index
            active: !view.app.inSidebar
            TapHandler { onTapped: { view.index = row.index; view.app.inSidebar = false; view.openPicked() } }
            Rectangle {
                id: icon
                x: 10; anchors.verticalCenter: parent.verticalCenter
                width: 46; height: 46; radius: 8
                color: row.c.raised
                Text {
                    anchors.centerIn: parent
                    text: Icons.g(row.modelData.icon); font.family: Icons.familyLight; font.pixelSize: 22
                    color: row.c.text
                }
            }
            Column {
                anchors.left: icon.right; anchors.leftMargin: 14
                anchors.right: parent.right; anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: row.modelData.name
                    font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                    color: row.c.title
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: row.modelData.about
                    font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.c.dim
                }
            }
        }
    }
    AppEmpty {
        anchors.centerIn: parent
        c: view.c
        visible: view.form.error !== "" && !view.form.templates.length
        danger: true
        text: view.form.error
    }
}
