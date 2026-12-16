import QtQuick
import qs

// A compact list of names to pick one from (#5311): the synth's and FM synth's presets, a SoundFont's families and a
// family's programs. Its rows are the sidebar's (kit/AppNavRow.qml) a size smaller: the picked one filled, its name
// heavier and brighter. More than fit scroll (the wheel, a drag); the picked one is scrolled into sight when it changes.
// `near` is the preset the sound was turned away from, framed faintly and its name in the accent. `back`, when set, is a row on top that
// goes up a level ("‹ Piano" over a family's programs, SoundPicker.qml); `action` a word of its own under the list
// (the synth's Vary), not one of its rows.
Item {
    id: block
    required property QtObject c
    property string label: ""                // its objectName's (shell.qml's checks)
    property var names: []
    property int current: -1
    property int near: -1
    property string back: ""
    property string action: ""
    signal picked(int i)
    signal wentBack()
    signal acted()
    objectName: "presets:" + label

    readonly property real rowHeight: 30
    readonly property alias view: list
    readonly property real footHeight: action !== "" ? 34 : 0

    // The picked one in sight, once the rows are laid out: from the top when it is among the first rows (so an early
    // layout's smaller height leaves no scroll behind), else in the middle of the view
    function reveal() {
        const i = current >= 0 ? current : near
        if (i < 0 || i >= names.length) { list.positionViewAtBeginning(); return }   // another family's, from its top
        if ((i + 1) * rowHeight <= list.height) list.positionViewAtBeginning()
        else list.positionViewAtIndex(i, ListView.Center)
    }
    onCurrentChanged: Qt.callLater(reveal)
    onNearChanged: Qt.callLater(reveal)
    onNamesChanged: Qt.callLater(reveal)
    onHeightChanged: Qt.callLater(reveal)

    component NameRow: Rectangle {
        id: row
        property string text
        property bool on: false
        property bool near: false
        property bool dim: false
        signal clicked()
        width: block.width
        height: block.rowHeight
        radius: 7
        color: on ? block.c.sel : hover.hovered ? block.c.hover : "transparent"
        // The preset turned away from: a faint frame, as the chips had it
        border.width: near ? 1 : 0
        border.color: Qt.rgba(block.c.primary.r, block.c.primary.g, block.c.primary.b, 0.5)
        Text {
            anchors.left: parent.left; anchors.leftMargin: 10
            anchors.right: parent.right; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: row.text
            font.family: block.c.font; font.pixelSize: Theme.size.body
            font.weight: row.on ? Theme.weight.demibold : Theme.weight.normal
            color: row.on ? block.c.title : row.near ? block.c.accent : row.dim ? block.c.dim : block.c.text
        }
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: row.clicked() }
    }

    NameRow {
        id: backRow
        visible: block.back !== ""
        text: "‹  " + block.back
        dim: true
        onClicked: block.wentBack()
    }

    ListView {
        id: list
        anchors.top: backRow.visible ? backRow.bottom : parent.top
        anchors.topMargin: backRow.visible ? 4 : 0
        anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: parent.bottom; anchors.bottomMargin: block.footHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: block.names
        delegate: NameRow {
            required property var modelData
            required property int index
            text: modelData
            on: index === block.current
            near: index !== block.current && index === block.near
            onClicked: block.picked(index)
        }
    }

    Chip {
        visible: block.action !== ""
        anchors.left: parent.left; anchors.leftMargin: 4
        anchors.bottom: parent.bottom
        c: block.c
        text: block.action
        onClicked: block.acted()
    }
}
