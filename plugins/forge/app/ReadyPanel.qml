import QtQuick
import qs
import qs.kit

// Before anything goes to the printer: the bed as the camera sees it, what is about to be printed, and the two
// things only the user knows: the bed is empty, and the filament is the right one. ⏎ says so and prints; one unticked
// holds it and says what to do. f prints it with another material, t chooses when it is ready (ReadyTime), w has Claude
// watch it (#4477: off each time, as its looks take tokens).
AppPanel {
    id: panel
    required property var store
    required property var actions
    required property var camera
    readonly property var it: actions.pending
    readonly property var e: actions.estimate
    readonly property string material: store.materialName(actions.material)
    readonly property bool ok: bed.on && filament.on && time.valid
    // The time isn't known yet: ⏎ waits for it, as a print that would finish at night is asked about first
    readonly property bool unknown: !time.known && !actions.noEstimate && !(it && it.draft && it.draft.error)
    property bool pressed: false
    onUnknownChanged: if (!unknown && pressed) { pressed = false; if (!time.ready) go() }
    visible: it !== null
    cardWidth: 560
    spacing: 14
    onVisibleChanged: if (visible) { bed.on = true; filament.on = true; watched.on = false; pressed = false; time.reset(); forceActiveFocus() }
    onOutsideTapped: actions.answered(false)
    function go() {
        if (ok && unknown) pressed = true
        else if (ok) actions.answered(true, time.ready, watched.on)
    }
    function leave() { if (time.mode === "at") time.back(); else actions.answered(false) }
    function now() { time.mode = "now"; forceActiveFocus(); go() }
    Keys.onPressed: k => {
        if (k.key === Qt.Key_Return || k.key === Qt.Key_Enter) { if (!k.isAutoRepeat) go() }
        else if (k.key === Qt.Key_Escape) leave()
        else if (k.text === "f") actions.nextMaterial()
        else if (k.text === "t") time.choose()
        else if (k.text === "w") watched.on = !watched.on
        else if (k.text === "n" && time.ready) { if (!k.isAutoRepeat) now() }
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
    ReadyTime {
        id: time
        visible: !panel.actions.noEstimate
        width: parent.width
        c: panel.c; store: panel.store
        seconds: panel.actions.roughly && panel.actions.roughly.seconds || 0
        onAccepted: panel.go()
        onLeaving: panel.forceActiveFocus()
    }
    AppCheck { id: bed; c: panel.c; label: time.ready ? "The bed is empty, and stays so until then" : "The bed is empty"; on: true; onAccepted: panel.go() }
    AppCheck { id: filament; c: panel.c; label: panel.material + " is loaded"; on: true; onAccepted: panel.go() }
    AppCheck { id: watched; c: panel.c; label: "Claude watches it through the camera"; onAccepted: panel.go() }
    // What holds it: a word to the user, not a failure, so caution rather than danger (as Files' Print panel's printer)
    AppNote {
        visible: !bed.on || !filament.on
        width: parent.width
        c: panel.c
        tone: Theme.caution
        glyph: "circle-alert"
        closable: false
        text: !bed.on ? "Take the last print off the bed first." : "Load " + panel.material + ", or press f to print with another filament."
    }
    // The kit's answers, as Files' Print panel's (#4927): large pills with their keys as caps
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: panel.c; large: true; strong: true; panelAnswer: true; cap: "⏎"
            glyph: time.ready ? "clock" : "printer"
            label: panel.pressed ? "Working out the time…" : time.ready ? "Start at " + panel.store.when(time.start) : "Print"
            opacity: panel.ok ? 1 : 0.4
            onClicked: panel.go()
        }
        AppButton { c: panel.c; large: true; panelAnswer: true; visible: time.ready > 0 && time.mode !== "at"; glyph: "printer"; label: "Print now"; cap: "n"; opacity: panel.ok ? 1 : 0.4; onClicked: panel.now() }
        AppButton { c: panel.c; large: true; panelAnswer: true; visible: time.known && time.mode !== "at"; glyph: "clock"; label: "Choose when it is ready"; cap: "t"; onClicked: time.choose() }
        AppButton { c: panel.c; large: true; panelAnswer: true; visible: panel.store.materials.length > 1 && time.mode !== "at"; glyph: "repeat"; label: "Change the filament"; cap: "f"; onClicked: panel.actions.nextMaterial() }
        AppButton { c: panel.c; large: true; quiet: true; panelAnswer: true; glyph: time.mode === "at" ? "arrow-left" : ""; label: time.mode === "at" ? "Back" : "Not now"; cap: "Esc"; onClicked: panel.leave() }
    }
}
