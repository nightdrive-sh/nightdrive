import QtQuick
import QtQuick.Shapes
import qs
import qs.kit

// A knob with detents for a choice of a few (#5377): the synth's Wave and Shift, each step a waveform. A small dial in
// the middle points at the step it stands on, and round it each step's wave is drawn where the pointer would be, the
// current one lit in the tile's colour. Click a wave to pick it; drag up or down (a step every `dragStep` px) or scroll
// to step through them; a double click away from the waves puts it back to `reset`. Sized as Knob.qml, so a tile's grid
// holds either; `ghost` and `touched` as Knob's (a MIDI keyboard's knob not caught yet, a finger on a Komplete Kontrol's).
// `value` is the step as a knob's 0–1 (shell.qml's turnKnob reads it); `picked` comes with the step chosen.
Item {
    id: dial
    required property QtObject c
    property string label
    property var icons: []                 // a name per step: sine, triangle, saw, square, none (wavesteps.js icons)
    property int step: 0
    property int reset: 0
    property bool exact: true              // the value is on its step (wavesteps.js exact)
    property color fill: c.primary
    property real ghost: -1
    property bool touched: false
    property string tip: ""
    property bool wheel: true              // off in a column that scrolls, as Knob's
    property real size: 34                 // the room Knob's arc takes, which the waves sit round
    property real topPad: 8
    signal picked(int i)
    signal started()
    signal finished()
    objectName: "knob:" + label
    implicitWidth: Math.max(size + 24, name.implicitWidth + 4)
    implicitHeight: topPad + size + 5 + name.implicitHeight

    readonly property int steps: icons.length
    readonly property real value: steps > 1 ? step / (steps - 1) : 0
    readonly property real sweep: 270
    readonly property real dragStep: 22
    readonly property real ring: 19        // the waves' distance from the middle
    readonly property real cx: width / 2
    readonly property real cy: topPad + size / 2 - 2
    readonly property bool active: area.containsMouse || area.pressed

    function angleOf(i) { return dial.sweep * ((steps > 1 ? i / (steps - 1) : 0.5) - 0.5) * Math.PI / 180 }
    function go(i) {
        const at = Math.max(0, Math.min(steps - 1, i))
        // The lit step again snaps a value between two (an old song's blend) onto it
        if (at !== step || !exact) picked(at)
    }
    // For checks (shell.qml's turnKnob): a drag of dy px up, as a hand's
    function turn(dy, fine) { started(); go(step + Math.round(dy / dragStep)); finished() }
    // The step whose wave is under (x, y), or -1
    function iconAt(x, y) {
        for (let i = 0; i < steps; i++) {
            const a = angleOf(i)
            if (Math.abs(x - (cx + ring * Math.sin(a))) <= 9 && Math.abs(y - (cy - ring * Math.cos(a))) <= 8) return i
        }
        return -1
    }

    // A finger on the keyboard's knob: a soft ring round the whole, faded as Knob's
    Rectangle {
        objectName: "touchRing"
        x: dial.cx - width / 2; y: dial.cy - height / 2
        width: dial.ring * 2 + 18; height: width; radius: width / 2
        color: Qt.rgba(dial.c.primary.r, dial.c.primary.g, dial.c.primary.b, 0.08)
        border.color: dial.c.primary; border.width: 1.5
        opacity: dial.touched ? 0.7 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
    }
    // The dial: a disc and its pointer at the step
    Rectangle {
        x: dial.cx - width / 2; y: dial.cy - height / 2
        width: 18; height: 18; radius: 9
        color: Qt.rgba(1, 1, 1, dial.active ? 0.10 : 0.06)
        border.color: Qt.rgba(1, 1, 1, dial.active ? 0.18 : 0.10); border.width: 1
        // From the middle to a dot at the rim, so it reads which way it points (a bare line read either way)
        Item {
            anchors.fill: parent
            rotation: dial.angleOf(dial.step) * 180 / Math.PI
            Rectangle { width: 2; height: 7; radius: 1; x: 8; y: 2; color: dial.fill }
            Rectangle { width: 5; height: 5; radius: 2.5; x: 6.5; y: 1; color: dial.fill }
        }
    }
    // A MIDI keyboard's knob not caught yet: a ring round the wave it stands at, to show which way to turn
    Rectangle {
        objectName: "ghost"
        readonly property int at: Math.round(Math.max(0, dial.ghost) * (dial.steps - 1))
        visible: dial.ghost >= 0
        width: 18; height: 14; radius: 5
        x: dial.cx + dial.ring * Math.sin(dial.angleOf(at)) - width / 2
        y: dial.cy - dial.ring * Math.cos(dial.angleOf(at)) - height / 2
        color: "transparent"
        border.color: dial.c.text; border.width: 1.2
        opacity: 0.6
    }
    // Each step's wave, drawn
    Repeater {
        model: dial.icons
        delegate: WaveIcon {
            required property string modelData
            required property int index
            readonly property real a: dial.angleOf(index)
            objectName: "step:" + modelData
            x: dial.cx + dial.ring * Math.sin(a) - width / 2
            y: dial.cy - dial.ring * Math.cos(a) - height / 2
            shape: modelData
            colour: index === dial.step ? dial.fill : dial.c.text
            opacity: index === dial.step ? 1 : hoverAt === index ? 0.85 : 0.4
            lineWidth: index === dial.step ? 1.8 : 1.3
            readonly property int hoverAt: area.containsMouse ? dial.iconAt(area.mouseX, area.mouseY) : -1
        }
    }
    Text {
        id: name
        anchors.horizontalCenter: parent.horizontalCenter
        y: dial.topPad + dial.size + 5
        text: dial.label
        font.family: dial.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: dial.active ? dial.c.title : dial.c.text
    }
    Tip {
        x: dial.cx - width / 2
        y: -height - 2
        c: dial.c; text: dial.tip; hovered: dial.active
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        preventStealing: true
        cursorShape: dial.iconAt(mouseX, mouseY) >= 0 ? Qt.PointingHandCursor : Qt.SizeVerCursor
        property real startY: 0
        property int startStep: 0
        property bool moved: false
        property real wheelSum: 0
        onPressed: m => { startY = m.y; startStep = dial.step; moved = false; dial.started() }
        onPositionChanged: m => {
            if (!pressed) return
            if (Math.abs(m.y - startY) > 4) moved = true
            if (moved) dial.go(startStep + Math.round((startY - m.y) / dial.dragStep))
        }
        onReleased: m => {
            // A click on a wave picks it; a drag has already stepped
            if (!moved) { const i = dial.iconAt(m.x, m.y); if (i >= 0) dial.go(i) }
            dial.finished()
        }
        onCanceled: dial.finished()
        onDoubleClicked: m => {
            if (dial.iconAt(m.x, m.y) >= 0) return
            dial.started(); dial.go(dial.reset); dial.finished()
        }
        // A step a wheel's notch; a touchpad's small deltas add up to one
        onWheel: w => {
            const d = dial.wheel ? w.angleDelta.y || ((w.modifiers & Qt.ShiftModifier) ? w.angleDelta.x : 0) : 0
            if (!d) { w.accepted = false; return }
            wheelSum += d
            if (Math.abs(wheelSum) < 120 && Math.abs(d) < 120) return
            const n = wheelSum > 0 ? 1 : -1
            wheelSum = 0
            dial.started(); dial.go(dial.step + n); dial.finished()
        }
    }
}
