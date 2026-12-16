import QtQuick
import qs

// A compact block of names to pick one from (#5311): the synth's and FM synth's presets, a SoundFont's families and
// their programs. Rows one under another in a fixed size, as many as its height holds; more than fit go on pages,
// turned with ‹ › or a page's dot under them (or the wheel over the block). The picked one is lit (`current`), the
// one a preset was turned away from is shown dimmer (`near`), and the page follows either when it changes from
// elsewhere (undo, another track). `action` is a word of its own in the foot, beside the pages (the synth's Vary).
Item {
    id: block
    required property QtObject c
    property string label: ""                // its objectName's, for shell.qml's turnPresets
    property var names: []
    property int current: -1
    property int near: -1
    property string action: ""
    signal picked(int i)
    signal acted()
    objectName: "presets:" + label

    readonly property real rowHeight: 24
    readonly property real footHeight: 24
    // The foot keeps its room even with one page, so the rows never depend on the page count
    readonly property int rows: Math.max(1, Math.floor((height - footHeight - 4) / rowHeight))
    readonly property int pages: Math.max(1, Math.ceil(names.length / rows))
    property int page: 0

    function turn(d) { page = (page + d + pages) % pages }     // round, so two pages are one click either way
    function follow() {
        const i = current >= 0 ? current : near
        page = i >= 0 ? Math.min(pages - 1, Math.floor(i / rows)) : Math.min(page, pages - 1)
    }
    onCurrentChanged: follow()
    onNearChanged: follow()
    onRowsChanged: follow()
    onNamesChanged: follow()

    Column {
        width: parent.width
        Repeater {
            model: block.rows
            delegate: Rectangle {
                id: row
                required property int index
                readonly property int i: block.page * block.rows + index
                readonly property bool on: i === block.current
                readonly property bool near: !on && i === block.near
                visible: i < block.names.length
                width: block.width
                height: block.rowHeight
                radius: 6
                color: on ? block.c.sel : hover.hovered ? block.c.hover : "transparent"
                border.width: on || near ? 1 : 0
                border.color: on ? block.c.primary : Qt.rgba(block.c.primary.r, block.c.primary.g, block.c.primary.b, 0.5)
                Text {
                    anchors.left: parent.left; anchors.leftMargin: 10
                    anchors.right: parent.right; anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: row.visible ? block.names[row.i] : ""
                    font.family: block.c.font; font.pixelSize: Theme.size.small
                    color: row.on ? block.c.title : row.near ? block.c.accent : block.c.dim
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: block.picked(row.i) }
            }
        }
    }

    // The wheel turns the pages, and is taken here rather than scrolling the panel (as a knob's turns the knob), but
    // with one page, or a sideways swipe, it is the panel's: it scrolls it in a narrow window. A touchpad sends many
    // small steps: a page per notch's worth (120), not one per step. Whether it was taken (preset_list_test.py).
    property real wheelSum: 0
    function wheel(dy) {
        if (pages < 2 || dy === 0) return false
        wheelSum += dy
        if (Math.abs(wheelSum) >= 120) { turn(wheelSum > 0 ? -1 : 1); wheelSum = 0 }
        return true
    }
    // No buttons: the rows' taps are theirs
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.NoButton
        onWheel: w => w.accepted = block.wheel(w.angleDelta.y)
    }

    // The foot: ‹ the pages' dots ›, and the action at the right
    Item {
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: block.footHeight
        Row {
            visible: block.pages > 1
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            component Arrow: Text {
                id: arrow
                property int step
                width: 18; height: block.footHeight
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                font.family: block.c.font; font.pixelSize: Theme.size.body
                color: arrowHover.hovered ? block.c.title : block.c.dim
                HoverHandler { id: arrowHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: block.turn(arrow.step) }
            }
            Arrow { text: "‹"; step: -1 }
            Repeater {
                model: block.pages
                delegate: Item {
                    required property int index
                    width: 12; height: block.footHeight
                    Rectangle {
                        anchors.centerIn: parent
                        width: 6; height: 6; radius: 3
                        color: index === block.page ? block.c.title : block.c.faint
                    }
                    TapHandler { onTapped: block.page = index }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                }
            }
            Arrow { text: "›"; step: 1 }
        }
        Chip {
            visible: block.action !== ""
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: block.footHeight
            c: block.c
            text: block.action
            onClicked: block.acted()
        }
    }
}
