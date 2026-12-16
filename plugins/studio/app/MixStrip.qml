import QtQuick
import QtQuick.Layouts
import qs

// The picked track in the mix: how loud, where left to right, how much of the song's reverb and delay it gets, and
// mute and solo. All four are knobs (Knob.qml), as the sound's controls beside them are (#5311): in one row when the
// panel has the room (`wide`), else two by two. Pan rests in the middle, so its arc fills from 12 o'clock.
ColumnLayout {
    id: strip
    required property QtObject c
    property var track: null
    property bool wide: false
    signal edit(var changes)
    signal started()
    signal finished()
    spacing: 0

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

    GridLayout {
        Layout.alignment: Qt.AlignHCenter
        columns: strip.wide ? 4 : 2
        columnSpacing: strip.wide ? 6 : 10
        rowSpacing: 6
        Repeater {
            model: strip.list
            delegate: Knob {
                required property var modelData
                readonly property real span: modelData.max - modelData.min
                readonly property real raw: strip.track ? strip.track[modelData.k] : modelData.reset
                Layout.preferredWidth: strip.wide ? 74 : 86
                size: 44
                topPad: 4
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
    Row {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 12        // apart from the knobs' words above, so they read as their own pair
        spacing: 6
        Chip { c: strip.c; text: "Mute"; on: strip.track ? strip.track.mute : false; onClicked: strip.edit({ mute: !strip.track.mute }) }
        Chip { c: strip.c; text: "Solo"; on: strip.track ? strip.track.solo : false; onClicked: strip.edit({ solo: !strip.track.solo }) }
    }
    Item { Layout.fillHeight: true }
}
