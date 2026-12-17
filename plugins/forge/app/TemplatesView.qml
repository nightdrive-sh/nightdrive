import QtQuick
import qs
import qs.kit

// The templates (#4586): shapes made from a few fields, without a CAD program. The first row designs one with Claude, the
// user's own come next (#4626), then Forge's. One opens on its page (TemplateDesk).
Item {
    id: view
    required property QtObject c
    required property var app               // the window: openTemplate(), inSidebar
    required property var form              // Form.qml
    readonly property alias list: list
    property int index: 0
    // { begin: true }, or { t, heading }: the heading over the first of its kind
    readonly property var rows: {
        const ts = form.templates, own = ts.filter(t => t.own), forge = ts.filter(t => !t.own)
        const group = (list, name) => list.map((t, i) => ({ t: t, heading: i === 0 ? name : "" }))
        return [{ begin: true, t: { name: "Design your own with Claude", about: "Say what you need, and it comes with the sizes to change", icon: "sparkles" }, heading: "" }]
            .concat(group(own, "Yours"), group(forge, own.length ? "Forge's" : "Ready-made"))
    }
    readonly property var picked: rows[index] && !rows[index].begin ? rows[index].t : null
    property string pickedId: ""            // it stays picked where another name or a new one moves it: d is about it
    function pickAt(i) { index = Math.max(0, Math.min(rows.length - 1, i)); pickedId = picked ? picked.id : "" }
    onRowsChanged: { const i = pickedId ? rows.findIndex(r => r.t.id === pickedId) : 0; pickAt(i >= 0 ? i : index) }
    function openPicked() { if (picked) app.openTemplate(picked.id, null); else app.beginDesign() }

    AppPageHeader {
        id: head
        width: parent.width
        c: view.c
        title: "Templates"
        subtitle: "Pick one, type its text and sizes, and print it, or say what you need"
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
        model: view.rows
        currentIndex: view.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: Item {
            id: place
            required property var modelData
            required property int index
            readonly property var t: modelData.t
            width: ListView.view.width
            height: row.y + row.height
            Text {
                visible: place.modelData.heading !== ""
                x: 10; y: 20
                text: place.modelData.heading
                font.family: view.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
                color: view.c.faint
            }
            AppRow {
                id: row
                y: place.modelData.heading ? 46 : 0
                width: parent.width
                c: view.c
                implicitHeight: 64
                selected: place.index === view.index
                active: !view.app.inSidebar
                TapHandler { onTapped: { view.pickAt(place.index); view.app.inSidebar = false; view.openPicked() } }
                Rectangle {
                    id: icon
                    x: 10; anchors.verticalCenter: parent.verticalCenter
                    width: 46; height: 46; radius: 8
                    color: row.c.raised
                    Text {
                        anchors.centerIn: parent
                        // One written by hand may name an icon there isn't
                        text: Icons.g(Icons.map[place.t.icon] !== undefined ? place.t.icon : "shapes"); font.family: Icons.familyLight; font.pixelSize: 22
                        color: place.modelData.begin ? row.c.primary : row.c.text
                    }
                }
                Column {
                    anchors.left: icon.right; anchors.leftMargin: 14
                    anchors.right: parent.right; anchors.rightMargin: 14
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Text {
                        width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: place.t.name
                        font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                        color: row.c.title
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: place.t.about
                        font.family: row.c.font; font.pixelSize: Theme.size.small
                        color: place.t.error && !place.t.empty ? row.c.danger : row.c.dim
                    }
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
