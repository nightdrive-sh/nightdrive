import QtQuick
import qs

// A whole number in a range as an AppField with − and + in its frame's right end (Files' copies, #4927): typed, counted
// with ↑ ↓ in the field, or clicked. value is the number read back (from when unreadable), ok whether the text is one
// in the range; set(n) puts one in, held to the range. ⏎ and Esc as AppField's: accepted, escaped. A read-only one
// (input.readOnly: Garage's settings while the VM runs, #4972) refuses its counting as it does typing: refused.
AppField {
    id: root
    property int from: 1
    property int to: 99
    readonly property real read: parseInt(text, 10)    // real: an int would wrap a long number into the range
    readonly property bool ok: /^\d+$/.test(text.trim()) && read >= from && read <= to
    readonly property int value: ok ? read : from
    endRoom: 52

    function set(n) { text = String(Math.max(from, Math.min(to, n))) }
    function count(n) { if (input.readOnly) refused(); else set(value + n) }
    keyFilter: e => {
        if (e.key === Qt.Key_Up) { count(1); e.accepted = true }
        else if (e.key === Qt.Key_Down) { count(-1); e.accepted = true }
    }

    // In the frame's right end, as AppDatePicker's calendar glyph; the keys stay in the field
    Row {
        parent: root.frame
        anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        AppIconButton {
            c: root.c; glyph: "minus"; glyphSize: 13; implicitWidth: 24; implicitHeight: 24
            tip: "Fewer"; keys: "↓"; tipSide: "above"
            opacity: root.value > root.from && !root.input.readOnly ? 1 : 0.4
            onClicked: root.count(-1)
        }
        AppIconButton {
            c: root.c; glyph: "plus"; glyphSize: 13; implicitWidth: 24; implicitHeight: 24
            tip: "More"; keys: "↑"; tipSide: "above"
            opacity: root.value < root.to && !root.input.readOnly ? 1 : 0.4
            onClicked: root.count(1)
        }
    }
}
