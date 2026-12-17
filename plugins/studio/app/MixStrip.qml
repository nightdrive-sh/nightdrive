import QtQuick
import QtQuick.Layouts
import qs
import "mix.js" as Mix

// The picked track in the mix: how loud, where left to right, how much of the song's reverb and delay it gets, and
// mute and solo. All four are knobs (Knob.qml), as the sound's controls beside them are (#5311), always two by two:
// Volume and Pan, then Reverb and Delay, with room above and between the rows; Mute and Solo stand beside them, as under
// them the panel's height left the rows too tight. Pan rests in the middle, so its arc fills from 12 o'clock.
RowLayout {
    id: strip
    required property QtObject c
    property var track: null
    property bool narrow: false             // a narrow window: the knobs as narrow as their names (#5350)
    signal edit(var changes)
    signal started()
    signal finished()
    spacing: 12

    // The controls and their ranges, the same as the Mixer page's (mix.js)
    readonly property var list: Mix.LIST
    function shown(k, v) { return Mix.shown(k, v) }

    // The knobs the size of the sound's beside them, their tops on one line with the sound's (Knob's own topPad), and
    // room between the rows (#5311)
    GridLayout {
        Layout.alignment: Qt.AlignTop
        columns: 2
        columnSpacing: 10
        rowSpacing: 16
        Repeater {
            model: strip.list
            delegate: Knob {
                required property var modelData
                readonly property real span: modelData.max - modelData.min
                readonly property real raw: strip.track ? strip.track[modelData.k] : modelData.reset
                Layout.preferredWidth: strip.narrow ? 74 : 86
                c: strip.c
                fill: strip.c.dim
                centred: modelData.centred === true
                label: modelData.label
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
