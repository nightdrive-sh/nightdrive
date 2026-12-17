import QtQuick
import QtQuick.Layouts

// The picked track in the mix: how loud, where left to right, how much of the song's reverb and delay it gets, and
// mute and solo.
ColumnLayout {
    id: strip
    required property QtObject c
    property var track: null
    signal edit(var changes)
    signal started()
    signal finished()
    spacing: 4

    Repeater {
        model: [
            { k: "volume", label: "Volume", from: "", to: "", reset: 0.8, min: 0, max: 1.2 },
            { k: "pan", label: "Pan", from: "Left", to: "Right", reset: 0, min: -1, max: 1 },
            { k: "reverb", label: "Reverb", from: "Dry", to: "Far", reset: 0.15, min: 0, max: 1 },
            { k: "delay", label: "Delay", from: "None", to: "Echoes", reset: 0, min: 0, max: 1 }
        ]
        delegate: MacroSlider {
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: 38
            c: strip.c
            fill: strip.c.dim
            label: modelData.label; from: modelData.from; to: modelData.to
            readonly property real span: modelData.max - modelData.min
            reset: (modelData.reset - modelData.min) / span
            value: strip.track ? (strip.track[modelData.k] - modelData.min) / span : 0
            onStarted: strip.started()
            onFinished: strip.finished()
            onMoved: v => {
                const o = {}
                o[modelData.k] = modelData.min + v * span
                strip.edit(o)
            }
        }
    }
    Row {
        spacing: 6
        Layout.topMargin: 4
        Chip { c: strip.c; text: "Mute"; on: strip.track ? strip.track.mute : false; onClicked: strip.edit({ mute: !strip.track.mute }) }
        Chip { c: strip.c; text: "Solo"; on: strip.track ? strip.track.solo : false; onClicked: strip.edit({ solo: !strip.track.solo }) }
    }
}
