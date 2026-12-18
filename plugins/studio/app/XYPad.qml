import QtQuick
import qs

// The FM synth's main control: a square to drag a dot round (the synth's own until its rows, #5364). Left to right goes
// from soft to metallic, bottom to top from struck to swelling: two controls at once, so the sound's
// character is found in one gesture. The sound under the dot is drawn behind it (the picture given as its child:
// FmPreview), and played while dragging.
Item {
    id: pad
    required property QtObject c
    property real xValue: 0.5               // Bright (the FM synth's Tone)
    property real yValue: 0.3               // Shape
    // Where a MIDI keyboard's knob for either way is while it hasn't caught the value (Recorder.qml), or -1: a faint line
    property real xGhost: -1
    property real yGhost: -1
    // A Komplete Kontrol A's knob on either way touched (#5424): a line in the theme's colour through the point, along
    // the way it moves it (across for x, up and down for y), as a knob's ring says which one a hand is on
    property bool xTouched: false
    property bool yTouched: false
    // What each way does, in words: up and down, left and right
    property string up: "↑ Swell"
    property string down: "↓ Struck"
    property string across: "Soft ← → Metallic"
    default property alias picture: holder.data
    signal moved(real x, real y)
    signal started()
    signal finished()

    Rectangle {
        anchors.fill: parent
        radius: 10
        color: Qt.rgba(0, 0, 0, 0.25)
        border.color: area.pressed ? pad.c.primary : pad.c.line
    }
    Item {
        id: holder
        anchors.fill: parent; anchors.margins: 10; anchors.topMargin: 22; anchors.bottomMargin: 22
        opacity: 0.55
    }
    // What each way does, along the edges, clear of the picture: up and down on the left, dark and bright at the foot.
    // A narrow pad (a narrow window, #5350) has the across shortened to its right end ("→ Bright"), then none, rather
    // than the two at the foot over each other
    TextMetrics { id: fullAcross; font.family: pad.c.font; font.pixelSize: Theme.size.body; text: pad.across }
    TextMetrics { id: shortAcross; font.family: pad.c.font; font.pixelSize: Theme.size.body; text: pad.acrossShort }
    TextMetrics { id: downText; font.family: pad.c.font; font.pixelSize: Theme.size.body; text: pad.down }
    readonly property string acrossShort: "→ " + across.split(" ").pop()
    readonly property real footRoom: width - 16 - 12 - downText.advanceWidth
    readonly property string acrossShown: fullAcross.advanceWidth <= footRoom ? across
                                         : shortAcross.advanceWidth <= footRoom ? acrossShort : ""
    Repeater {
        model: [
            { t: pad.up, left: true, top: true }, { t: pad.down, left: true, top: false },
            { t: pad.acrossShown, left: false, top: false }
        ]
        delegate: Text {
            required property var modelData
            x: modelData.left ? 8 : pad.width - width - 8
            y: modelData.top ? 6 : pad.height - height - 6
            text: modelData.t
            font.family: pad.c.font; font.pixelSize: Theme.size.body
            color: pad.c.faint
        }
    }
    Rectangle {
        objectName: "xGhost"
        visible: pad.xGhost >= 0
        x: pad.xGhost * (pad.width - 20) + 10; y: 10
        width: 1; height: pad.height - 20
        color: pad.c.text; opacity: 0.45
    }
    Rectangle {
        objectName: "yGhost"
        visible: pad.yGhost >= 0
        x: 10; y: (1 - pad.yGhost) * (pad.height - 20) + 10
        width: pad.width - 20; height: 1
        color: pad.c.text; opacity: 0.45
    }
    Rectangle {
        objectName: "xTouch"
        x: 10; y: (1 - pad.yValue) * (pad.height - 20) + 10 - height / 2
        width: pad.width - 20; height: 2; radius: 1
        color: pad.c.primary
        opacity: pad.xTouched ? 0.6 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
    }
    Rectangle {
        objectName: "yTouch"
        x: pad.xValue * (pad.width - 20) + 10 - width / 2; y: 10
        width: 2; height: pad.height - 20; radius: 1
        color: pad.c.primary
        opacity: pad.yTouched ? 0.6 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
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
