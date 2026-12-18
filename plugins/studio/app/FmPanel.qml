import QtQuick
import QtQuick.Layouts
import qs
import "presets.js" as Presets
import "fm_presets.js" as FmPresets

// The FM synth's panel (#5289), as the picked FM track has it: the pad (Tone × Shape: soft to metallic, struck to
// swelling), the presets to start from (fm_presets.js), and its plain-word knobs (Bell, Length, Width, Motion, Bite,
// Glide; Knob.qml, which a MIDI keyboard's eight knobs turn too, Recorder.qml), with the octave and mono under them. Each
// change is heard at once: a short note plays after it (unless the song is playing), so turning a control is listening
// to it. `synth` is the track's `fm`. The synth's own page is SynthRows.qml (#5364), which this was until it had rows.
Item {
    id: panel
    required property QtObject c
    clip: true
    property var synth: null
    property bool playing: false
    property var touched: ({})                 // the controls a touched hardware knob turns (Recorder.qml, #5424)
    property var ghosts: ({})                  // where a MIDI keyboard's uncaught knobs are, by control (Recorder.qml)
    objectName: "fmPanel"
    signal edit(var changes)
    signal started()
    signal finished()
    signal audition()

    function change(k, v) {
        const o = {}
        o[k] = v
        panel.edit(o)
        if (!playing) hearSoon.restart()
    }
    Timer { id: hearSoon; interval: 120; onTriggered: panel.audition() }

    readonly property var presets: FmPresets.LIST
    readonly property var macros: FmPresets.MACROS
    readonly property var nearest: synth ? Presets.nearest(synth, presets, macros, "fm")
                                         : ({ name: "", exact: false })
    readonly property var knobList: [
        { k: "bell", label: "Bell", reset: 0 },
        { k: "length", label: "Length", reset: 0.55 },
        { k: "width", label: "Width", reset: 0.35 },
        { k: "motion", label: "Motion", reset: 0.25 },
        { k: "bite", label: "Bite", reset: 0.55 },
        { k: "glide", label: "Glide", reset: 0 }
    ]
    function indexOf(name) {
        for (let i = 0; i < presets.length; i++) if (presets[i].name === name) return i
        return -1
    }
    // The pad's across: Tone (how hard its modulators drive)
    readonly property string xKey: "tone"
    // In a narrow window the presets and the pad give way (#5350), down to room for two knobs (and a scroll bar) beside
    // them, and then the knobs wrap into a column that scrolls; its narrowest: the presets', the pad's and one knob's
    readonly property int presetsWidth: width >= 640 ? 130 : 100
    readonly property int padWidth: Math.max(110, Math.min(260, height * 1.35, width - presetsWidth - 36 - 160))
    readonly property int minWidth: 100 + 18 + 110 + 18 + 80

    RowLayout {
        anchors.fill: parent
        spacing: 18

        // The presets first, a list of rows at the left as an instrument track's (PresetList.qml)
        PresetList {
            Layout.preferredWidth: panel.presetsWidth
            Layout.fillHeight: true
            label: "fm"
            c: panel.c
            names: panel.presets.map(p => p.name)
            current: panel.nearest.exact ? panel.indexOf(panel.nearest.name) : -1
            near: panel.nearest.exact ? -1 : panel.indexOf(panel.nearest.name)
            onPicked: i => {
                const p = panel.presets[i]
                panel.started()
                // A whole setting: an FM preset's left-out controls at their defaults
                panel.edit(FmPresets.full(p.fm))
                panel.finished()
                if (!panel.playing) hearSoon.restart()
            }
        }

        XYPad {
            Layout.preferredWidth: panel.padWidth
            Layout.fillHeight: true
            c: panel.c
            xValue: panel.synth ? panel.synth[panel.xKey] : 0.5
            yValue: panel.synth ? panel.synth.shape : 0.3
            xGhost: panel.ghosts[panel.xKey] !== undefined ? panel.ghosts[panel.xKey] : -1
            yGhost: panel.ghosts.shape !== undefined ? panel.ghosts.shape : -1
            xTouched: panel.touched[panel.xKey] === true
            yTouched: panel.touched.shape === true
            up: "↑ Swell"
            down: "↓ Struck"
            across: "Soft ← → Metallic"
            onStarted: panel.started()
            onFinished: panel.finished()
            onMoved: (x, y) => {
                const o = { shape: y }
                o[panel.xKey] = x
                panel.edit(o)
                if (!panel.playing) hearSoon.restart()
            }
            FmPreview { anchors.fill: parent; c: panel.c; fm: panel.synth }
        }

        // The knobs, and under them at the foot the octave and mono, and Vary: one column, which scrolls once the
        // knobs have wrapped past the panel's height
        VScroll {
            id: knobBox
            Layout.fillWidth: true
            Layout.fillHeight: true
            c: panel.c

            Flow {
                id: knobs
                width: knobBox.contentWidth
                spacing: 8
                // As many whole knobs a row as fit, sharing the row: all on one line in a wide window, else they wrap
                readonly property int count: panel.knobList.length
                readonly property int perRow: Math.max(1, Math.min(count, Math.floor((width + spacing) / (68 + spacing))))
                readonly property real knobWidth: Math.floor(Math.min(84, (width - spacing * (perRow - 1)) / perRow))
                Repeater {
                    model: panel.knobList
                    delegate: Knob {
                        required property var modelData
                        width: knobs.knobWidth
                        wheel: !knobBox.canScroll
                        c: panel.c
                        label: modelData.label; reset: modelData.reset
                        value: panel.synth ? panel.synth[modelData.k] : 0
                        ghost: panel.ghosts[modelData.k] !== undefined ? panel.ghosts[modelData.k] : -1
                        touched: panel.touched[modelData.k] === true
                        onStarted: panel.started()
                        onFinished: panel.finished()
                        onMoved: v => panel.change(modelData.k, v)
                    }
                }
            }
            // The foot at the bottom while everything fits
            Item { width: 1; height: Math.max(0, knobBox.height - knobs.height - foot.height - knobBox.spacing * 2) }
            // The foot: the octave and mono, and Vary at the right, or on a line of its own when there's no room
            Flow {
                id: foot
                width: knobBox.contentWidth
                spacing: 6
                Chip { id: down; c: panel.c; text: "−"; onClicked: panel.change("octave", Math.max(-3, panel.synth.octave - 1)) }
                Text {
                    id: octave
                    width: 76; height: down.height
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    text: "Octave " + (panel.synth && panel.synth.octave > 0 ? "+" : "") + (panel.synth ? panel.synth.octave : 0)
                    font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.text
                }
                Chip { id: up; c: panel.c; text: "+"; onClicked: panel.change("octave", Math.min(3, panel.synth.octave + 1)) }
                Chip {
                    id: mono
                    c: panel.c
                    text: panel.synth && panel.synth.mono ? "Mono" : "Poly"
                    on: panel.synth ? panel.synth.mono : false
                    onClicked: panel.change("mono", !panel.synth.mono)
                }
                Item {
                    width: Math.max(0, foot.width - down.width - octave.width - up.width - mono.width - vary.width - foot.spacing * 5)
                    height: 1
                }
                // Vary at the right: a nudge to the setting as it is, not a preset of its own
                Chip {
                    id: vary
                    c: panel.c
                    text: "⚄ Vary"
                    onClicked: {
                        panel.started()
                        panel.edit(Presets.vary(panel.synth, 0.12, panel.macros))
                        panel.finished()
                        if (!panel.playing) hearSoon.restart()
                    }
                }
            }
        }
    }
}
