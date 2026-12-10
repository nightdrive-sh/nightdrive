import QtQuick
import qs

// One of a few, as chips in a row that wraps, for the panels (the list a new task goes in): a handful people see all at
// once, where a menu would hide them. Tab reaches it; ← → (h l) move the pick, as the arrows do elsewhere in the apps;
// ⏎ comes out as accepted (the panel saves), Esc as escaped. An option with an icon gets that glyph, in its color or the
// name's (a project's, as the Tasks sidebar draws it, #4825); one with only a color gets a dot of it. The chips are pills,
// as the kit's buttons are (#4959). segmented: a few short ones that are one setting (Tasks' Due: Today, Tomorrow, No due)
// show as the kit's AppSegments instead, one framed pill, its frame in the theme colour while the keys are on it; the keys
// are the same.
FocusScope {
    id: root
    required property QtObject c
    property string label
    property var options: []            // [{ id, name, color?, icon? }]
    property string picked: ""          // the id
    // More than this tall (px, 0: no limit), the chips scroll, the picked one kept in sight: hundreds of a user's own
    // (Tasks' projects in New task, #4768) would make a window taller than the screen
    property real maxHeight: 0
    property bool segmented: false
    readonly property int chipHeight: 32    // a row's, for a maxHeight of so many rows
    signal accepted()
    signal escaped()
    activeFocusOnTab: true
    implicitHeight: (title.visible ? title.implicitHeight + 6 : 0) + (segmented ? segments.height : scroller.height)
    implicitWidth: segmented ? segments.implicitWidth : flow.implicitWidth

    function step(n) {
        const i = options.findIndex(x => x.id === picked)
        if (options.length) picked = options[Math.max(0, Math.min(options.length - 1, i + n))].id
    }
    function reveal() {
        const chip = chips.itemAt(options.findIndex(x => x.id === picked))
        if (!chip || !scroller.interactive) return
        if (chip.y < scroller.contentY) scroller.contentY = chip.y
        else if (chip.y + chip.height > scroller.contentY + scroller.height)
            scroller.contentY = chip.y + chip.height - scroller.height
    }
    onPickedChanged: Qt.callLater(reveal)
    // h and l alone: with Ctrl or ⌘ they are the app's keys; a held ⏎ accepts once, as AppMenu's (#4775)
    Keys.onPressed: e => {
        const letter = !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))
        if (e.key === Qt.Key_Left || (letter && e.key === Qt.Key_H)) step(-1)
        else if (e.key === Qt.Key_Right || (letter && e.key === Qt.Key_L)) step(1)
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (!e.isAutoRepeat) accepted() }
        else if (e.key === Qt.Key_Escape) escaped()
        else return
        e.accepted = true
    }

    Text { id: title; textFormat: Text.PlainText; visible: root.label !== ""; text: root.label; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body }
    AppSegments {
        id: segments
        visible: root.segmented
        y: title.visible ? title.implicitHeight + 6 : 0
        c: root.c
        large: true
        options: root.segmented ? root.options.map(o => ({ label: o.name })) : []
        current: root.options.findIndex(o => o.id === root.picked)
        border.color: root.activeFocus ? root.c.primary : root.c.line
        onPicked: i => { root.picked = root.options[i].id; root.forceActiveFocus() }
    }
    Flickable {
        id: scroller
        visible: !root.segmented
        y: title.visible ? title.implicitHeight + 6 : 0
        width: root.width
        height: root.maxHeight > 0 ? Math.min(flow.implicitHeight, root.maxHeight) : flow.implicitHeight
        contentHeight: flow.implicitHeight
        interactive: contentHeight > height
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
        onHeightChanged: Qt.callLater(root.reveal)
        Flow {
            id: flow
            width: root.width
            spacing: 6
            Repeater {
                id: chips
                model: root.options
                delegate: Rectangle {
                    id: chip
                    required property var modelData
                    readonly property bool on: modelData.id === root.picked
                    width: row.implicitWidth + 28; height: root.chipHeight; radius: height / 2
                    color: on ? root.c.sel : hover.hovered ? root.c.hover : "transparent"
                    // The frame shows where the keys are: on the picked chip while the chips have the focus
                    border.color: on && root.activeFocus ? root.c.primary : root.c.line
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { root.picked = chip.modelData.id; root.forceActiveFocus() } }
                    Row {
                        id: row
                        anchors.centerIn: parent
                        spacing: 7
                        Text {
                            textFormat: Text.PlainText
                            visible: !!chip.modelData.icon
                            anchors.verticalCenter: parent.verticalCenter
                            text: visible ? Icons.g(chip.modelData.icon) : ""
                            font.family: Icons.familyLight; font.pixelSize: 15
                            color: chip.modelData.color || name.color
                        }
                        Rectangle {
                            visible: !!chip.modelData.color && !chip.modelData.icon
                            anchors.verticalCenter: parent.verticalCenter
                            width: 9; height: 9; radius: 5
                            color: chip.modelData.color || "transparent"
                        }
                        Text {
                            id: name
                            textFormat: Text.PlainText
                            anchors.verticalCenter: parent.verticalCenter
                            text: chip.modelData.name
                            color: chip.on ? root.c.title : root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.small
                        }
                    }
                }
            }
        }
    }
}
