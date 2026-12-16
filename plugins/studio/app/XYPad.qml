import QtQuick

// The synth's main control: a square to drag a dot round. Left to right goes from dark to bright, bottom to top from a
// short pluck to a long swelling pad: two controls at once, so the sound's character is found in one gesture. The
// sound under the dot is drawn behind it (SoundPreview), and played while dragging.
Item {
    id: pad
    required property QtObject c
    property real xValue: 0.5               // Bright
    property real yValue: 0.3               // Shape
    property alias preview: preview
    signal moved(real x, real y)
    signal started()
    signal finished()

    Rectangle {
        anchors.fill: parent
        radius: 10
        color: Qt.rgba(0, 0, 0, 0.25)
        border.color: area.pressed ? pad.c.primary : pad.c.line
    }
    SoundPreview {
        id: preview
        anchors.fill: parent; anchors.margins: 10; anchors.topMargin: 22; anchors.bottomMargin: 22
        c: pad.c
        opacity: 0.55
    }
    // What each way does, along the edges, clear of the picture: up and down on the left, dark and bright at the foot,
    // and what the pad as a whole sets at the top right, as the knobs beside it are other controls
    Repeater {
        model: [
            { t: "↑ Pad", left: true, top: true }, { t: "↓ Pluck", left: true, top: false },
            { t: "Sets brightness and shape", left: false, top: true },
            { t: "Dark ← → Bright", left: false, top: false }
        ]
        delegate: Text {
            required property var modelData
            x: modelData.left ? 8 : pad.width - width - 8
            y: modelData.top ? 6 : pad.height - height - 6
            text: modelData.t
            font.family: pad.c.font; font.pixelSize: 10
            color: pad.c.faint
        }
    }
    Rectangle {
        x: pad.xValue * (pad.width - 20) + 10 - width / 2
        y: (1 - pad.yValue) * (pad.height - 20) + 10 - height / 2
        width: 18; height: 18; radius: 9
        color: pad.c.accent
        border.color: pad.c.title; border.width: area.pressed ? 2 : 0
        Rectangle { anchors.centerIn: parent; width: 34; height: 34; radius: 17; color: "transparent"
                    border.color: pad.c.accent; opacity: 0.35 }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        cursorShape: Qt.CrossCursor
        preventStealing: true
        function emitAt(m) {
            pad.moved(Math.max(0, Math.min(1, (m.x - 10) / (pad.width - 20))),
                      Math.max(0, Math.min(1, 1 - (m.y - 10) / (pad.height - 20))))
        }
        onPressed: m => { pad.started(); emitAt(m) }
        onPositionChanged: m => { if (pressed) emitAt(m) }
        onReleased: pad.finished()
    }
}
