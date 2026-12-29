import QtQuick
import qs
import "SettingsFrame.js" as Frame

// One of several at a Settings row's end: two or three as AppSegments, four or more as AppSelect's menu. value is the setting as it is,
// and stays so until the app changes it: chosen(id) asks. ← → change it on its row, ⏎ takes the next one or opens the menu
Item {
    id: root
    required property QtObject c
    property var options: []                // [{ id, name }], and what else AppSelect's take
    property string value
    property bool menu: options.length > 3
    property int menuWidth: 190
    property string label                   // over the menu, where no row's words say what it is
    signal chosen(string id)
    readonly property int at: options.findIndex(o => o.id === value)
    implicitWidth: menu ? menuWidth : parts.implicitWidth
    implicitHeight: menu ? list.implicitHeight : parts.implicitHeight
    opacity: enabled ? 1 : 0.45
    function act() { if (menu) list.open(); else if (options.length) chosen(options[(at + 1) % options.length].id) }
    function turn(by) { const to = options[at + by]; if (to) chosen(to.id); return true }

    AppSegments {
        id: parts
        visible: !root.menu
        c: root.c
        options: root.menu ? [] : root.options.map(o => ({ label: o.name }))
        current: root.at
        onPicked: i => { if (i !== root.at) root.chosen(root.options[i].id) }
    }
    AppSelect {
        id: list
        visible: root.menu
        width: parent.width
        c: root.c; label: root.label
        activeFocusOnTab: false
        options: root.menu ? root.options : []
        // Its own pick is put back: it shows value, whatever becomes of the choice
        onPickedChanged: { const to = picked; if (to === root.value) return; picked = root.value; root.chosen(to) }
        // Its menu gone, the keys are the rows' again
        onActiveFocusChanged: if (activeFocus && !isOpen) Qt.callLater(root.leave)
    }
    function leave() { const f = Frame.of(root); if (f && list.activeFocus && !list.isOpen) f.forceActiveFocus() }
    onValueChanged: list.picked = value
    Component.onCompleted: list.picked = value
}
