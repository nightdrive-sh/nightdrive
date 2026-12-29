import QtQuick
import qs
import "SettingsFrame.js" as Frame

// What ↑ ↓ stop at on a page of AppSettings, with its ground while it is the picked one. ⏎ does what the first control in it that shows does:
// a switch turns, a choice changes, a button is pressed, a field takes the keys. One with no such control isn't stopped at. AppSettingsRow is
// one; a field or button of its own on a page goes inside a bare one. AppSettings knows these by settingsStop, act() and turn(), so a part may
// be one without being built on this (AppSettingsPick, AppSettingsNumbers)
Item {
    id: root
    required property QtObject c
    property var holders: [inner]           // the items whose children are looked through for the control
    default property alias content: inner.data
    property bool current: false            // AppSettings sets this and frame
    property var frame: null
    property int bleed: 6                   // how far the ground goes over and under what is in it
    readonly property bool here: current && !!frame && !frame.aside
    readonly property Item control: {
        for (const h of holders) for (const it of Array.from(h.children)) if (it.visible && (it.act || it.pill === true || it.input)) return it
        return null
    }
    readonly property bool settingsStop: visible && control !== null
    onSettingsStopChanged: { const f = Frame.of(parent); if (f) Qt.callLater(f.settle) }
    function act() {
        if (!control || !control.enabled) return
        if (control.act) control.act()
        else if (control.input) { control.input.forceActiveFocus(); control.input.selectAll() }
        else control.clicked()
    }
    // ← →: true when it has a choice to change
    function turn(by) { return !!control && !!control.turn && (!control.enabled || control.turn(by)) }
    width: parent ? parent.width : 0
    implicitHeight: inner.height
    TapHandler { onTapped: { const f = Frame.of(root); if (f && root.settingsStop) { f.pick(root); f.aside = false } } }
    Rectangle {
        visible: root.current
        anchors { fill: parent; leftMargin: -12; rightMargin: -12; topMargin: -root.bleed; bottomMargin: -root.bleed }
        radius: root.c.radius
        color: root.c.rowFill(false, root.here, !root.here, false, true)
        border.color: root.c.rowLine(false, root.here, !root.here, root.here, true)
        border.width: root.c.rowFramed(root.here, root.here) ? 2 : 1
    }
    Item { id: inner; width: parent.width; height: childrenRect.height }
}
