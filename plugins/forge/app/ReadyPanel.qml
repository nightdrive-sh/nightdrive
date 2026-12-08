import QtQuick
import qs
import qs.kit

// Before anything goes to the printer: the bed as the camera sees it, what is about to be printed, and the two
// things only the user knows: the bed is empty, and the filament is the right one. ⏎ says so and prints; one unticked
// holds it and says what to do. f prints it with another material.
AppPanel {
    id: panel
    required property var store
    required property var actions
    required property var camera
    readonly property var it: actions.pending
    readonly property var e: actions.estimate
    readonly property string material: store.materialName(actions.material)
    readonly property bool ok: bed.on && filament.on
    visible: it !== null
    cardWidth: 560
    spacing: 14
    onVisibleChanged: if (visible) { bed.on = true; filament.on = true; forceActiveFocus() }
    onOutsideTapped: actions.answered(false)
    function go() { if (ok) actions.answered(true) }
    Keys.onPressed: k => {
        if (k.key === Qt.Key_Return || k.key === Qt.Key_Enter) { if (!k.isAutoRepeat) go() }
        else if (k.key === Qt.Key_Escape) actions.answered(false)
        else if (k.text === "f") actions.nextMaterial()
        else return
        k.accepted = true
    }

    Column {
        width: parent.width
        spacing: 5
        Text {
            text: "Ready to print?"
            font.family: panel.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium; color: panel.c.title
        }
        Text {
            width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: panel.it ? [panel.it.p.name, panel.store.amount(panel.it.p, panel.actions.copies)]
                .concat(panel.e ? [panel.store.duration(panel.e.seconds), panel.store.grams(panel.e.grams)] : []).join("  ·  ") : ""
            font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.dim
        }
    }
    CameraView {
        visible: seen
        width: parent.width; height: Math.min(width * ratio, panel.height * 0.4)
        c: panel.c; camera: panel.camera
    }
    AppCheck { id: bed; c: panel.c; label: "The bed is empty"; on: true; onAccepted: panel.go() }
    AppCheck { id: filament; c: panel.c; label: panel.material + " is loaded"; on: true; onAccepted: panel.go() }
    Text {
        visible: !panel.ok
        width: parent.width; wrapMode: Text.Wrap
        text: !bed.on ? "Take the last print off the bed first." : "Load " + panel.material + ", or press f to print with another filament."
        font.family: panel.c.font; font.pixelSize: Theme.size.small; color: panel.c.danger
    }
    Flow {
        width: parent.width
        spacing: 8
        AppPanelButton { c: panel.c; label: "Print"; strong: true; keys: ["Enter"]; opacity: panel.ok ? 1 : 0.4; onClicked: panel.go() }
        AppPanelButton { c: panel.c; visible: panel.store.materials.length > 1; label: "Change the filament"; keys: ["f"]; onClicked: panel.actions.nextMaterial() }
        AppPanelButton { c: panel.c; label: "Not now"; keys: ["Esc"]; onClicked: panel.actions.answered(false) }
    }
}
