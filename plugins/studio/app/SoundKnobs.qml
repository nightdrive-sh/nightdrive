import QtQuick
import qs

// A sampled track's knobs (a SoundFont instrument's: engine/src/sampled_shape.rs), in the order the MIDI keyboard's
// first six knobs turn them (Recorder.qml). Each one's default leaves the instrument as recorded, and a double click
// goes back to it. A turn is heard: a short note plays after it unless the song is playing, as the synth's knobs do.
Flow {
    id: knobs
    required property QtObject c
    property var sound: null               // the track's `sound`, or null for one saved before it (all defaults)
    property bool playing: false
    property real knobWidth: 78
    property bool wheel: true              // the knobs turn with the wheel (not in a column that scrolls: VScroll.qml)
    property var touched: ({})             // the controls a touched hardware knob turns (Recorder.qml, #5424)
    property var ghosts: ({})              // where a MIDI keyboard's uncaught knobs are, by control (Recorder.qml)
    spacing: 8
    objectName: "soundKnobs"
    signal edit(var changes)
    signal started()
    signal finished()
    signal audition()

    // The engine's defaults (project.rs SoundParams): the instrument as the SoundFont plays it
    readonly property var defaults: ({ bright: 1, resonance: 0, attack: 0, release: 0, drive: 0, tune: 0.5 })
    readonly property var list: [
        { k: "bright", label: "Brightness" },
        { k: "resonance", label: "Resonance" },
        { k: "attack", label: "Attack" },
        { k: "release", label: "Release" },
        { k: "drive", label: "Drive" },
        { k: "tune", label: "Tune" }
    ]
    function valueOf(k) { return knobs.sound && knobs.sound[k] !== undefined ? knobs.sound[k] : knobs.defaults[k] }

    Timer { id: hearSoon; interval: 120; onTriggered: knobs.audition() }

    Repeater {
        model: knobs.list
        delegate: Knob {
            required property var modelData
            width: knobs.knobWidth
            wheel: knobs.wheel
            // Resonance rings at Brightness's cutoff: with Brightness all the way open there is no filter to ring, so
            // it shows as resting until Brightness comes down
            opacity: modelData.k === "resonance" && knobs.valueOf("bright") >= 1 ? 0.45 : 1
            c: knobs.c
            label: modelData.label
            reset: knobs.defaults[modelData.k]
            value: knobs.valueOf(modelData.k)
            ghost: knobs.ghosts[modelData.k] !== undefined ? knobs.ghosts[modelData.k] : -1
            touched: knobs.touched[modelData.k] === true
            onStarted: knobs.started()
            onFinished: knobs.finished()
            onMoved: v => {
                const o = {}
                o[modelData.k] = v
                knobs.edit(o)
                if (!knobs.playing) hearSoon.restart()
            }
        }
    }
}
