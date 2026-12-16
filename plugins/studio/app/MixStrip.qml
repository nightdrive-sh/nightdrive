import QtQuick
import QtQuick.Layouts
import qs

// The picked track in the mix: how loud, where left to right, how much of the song's reverb and delay it gets, and
// mute and solo. All four are knobs (Knob.qml), as the sound's controls beside them are (#5311), always two by two:
// Volume and Pan, then Reverb and Delay, with room above and between the rows; Mute and Solo stand beside them, as under
// them the panel's height left the rows too tight. Pan rests in the middle, so its arc fills from 12 o'clock.
RowLayout {
    id: strip
    required property QtObject c
    property var track: null
    signal edit(var changes)
    signal started()
    signal finished()
    spacing: 12

    // Each knob's 0–1 is mapped onto its value's own range (volume goes past 1 for a little headroom)
    readonly property var list: [
        { k: "volume", label: "Volume", from: "Silent", to: "Loud", reset: 0.8, min: 0, max: 1.2 },
        { k: "pan", label: "Pan", from: "Left", to: "Right", reset: 0, min: -1, max: 1, centred: true },
        { k: "reverb", label: "Reverb", from: "Dry", to: "Far", reset: 0.15, min: 0, max: 1 },
        { k: "delay", label: "Delay", from: "None", to: "Echoes", reset: 0, min: 0, max: 1 }
    ]
    function shown(k, v) {
        if (k !== "pan") return String(Math.round(v * 100))
        if (Math.abs(v) < 0.005) return "C"
        return (v < 0 ? "L" : "R") + Math.round(Math.abs(v) * 100)
    }

    // Room above the knobs and between their rows, so the words under the first don't touch the second (#5311)
    GridLayout {
        Layout.alignment: Qt.AlignTop
        Layout.topMargin: 16
        columns: 2
        columnSpacing: 10
        rowSpacing: 22
        Repeater {
            model: strip.list
            delegate: Knob {
                required property var modelData
                readonly property real span: modelData.max - modelData.min
                readonly property real raw: strip.track ? strip.track[modelData.k] : modelData.reset
                Layout.preferredWidth: 86
                size: 44
                topPad: 0
                c: strip.c
                fill: strip.c.dim
                centred: modelData.centred === true
                label: modelData.label; from: modelData.from; to: modelData.to
                reset: (modelData.reset - modelData.min) / span
                value: (raw - modelData.min) / span
                valueText: strip.shown(modelData.k, raw)
                onStarted: strip.started()
                onFinished: strip.finished()
                onMoved: v => {
                    const o = {}
                    o[modelData.k] = modelData.min + v * span
                    strip.edit(o)
                }
            }
        }
    }
    Column {
        Layout.alignment: Qt.AlignVCenter
        spacing: 8
        Chip { c: strip.c; text: "Mute"; width: 56; on: strip.track ? strip.track.mute : false; onClicked: strip.edit({ mute: !strip.track.mute }) }
        Chip { c: strip.c; text: "Solo"; width: 56; on: strip.track ? strip.track.solo : false; onClicked: strip.edit({ solo: !strip.track.solo }) }
    }
}
