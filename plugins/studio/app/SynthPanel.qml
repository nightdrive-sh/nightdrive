import QtQuick
import QtQuick.Layouts
import qs
import "presets.js" as Presets

// Studio's synth, as the picked track has it: the pad (Bright × Shape), the presets to start from, and five plain-word
// knobs (Knob.qml: each an amount, so a round control rather than a slider's length; the MIDI keyboard's eight knobs
// turn the same values, Recorder.qml). More holds what fine-tunes it (sub, resonance, glide, octave, mono). Each change is heard at once: a short
// note plays after it (unless the song is playing), so turning a control is listening to it.
Item {
    id: panel
    required property QtObject c
    clip: true
    property var synth: null
    property bool playing: false
    property bool more: false
    objectName: "synthPanel"             // shell.qml's showMore (pictures over IPC)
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

    readonly property var nearest: synth ? Presets.nearest(synth) : ({ name: "", exact: false })

    RowLayout {
        anchors.fill: parent
        spacing: 18

        XYPad {
            Layout.preferredWidth: Math.min(260, panel.height * 1.35)
            Layout.fillHeight: true
            c: panel.c
            xValue: panel.synth ? panel.synth.bright : 0.5
            yValue: panel.synth ? panel.synth.shape : 0.3
            preview.synth: panel.synth
            onStarted: panel.started()
            onFinished: panel.finished()
            onMoved: (x, y) => { panel.edit({ bright: x, shape: y }); if (!panel.playing) hearSoon.restart() }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Flow {
                // With More in a window too narrow for the eight knobs on one line (1280 and less), the presets step
                // aside for the knobs' second row: the panel's height holds one or the other, not both
                visible: !panel.more || knobs.oneRow
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: Presets.LIST
                    delegate: Chip {
                        required property var modelData
                        c: panel.c
                        text: modelData.name
                        on: panel.nearest.exact && panel.nearest.name === modelData.name
                        near: !panel.nearest.exact && panel.nearest.name === modelData.name
                        onClicked: {
                            panel.started()
                            panel.edit(JSON.parse(JSON.stringify(modelData.synth)))
                            panel.finished()
                            if (!panel.playing) hearSoon.restart()
                        }
                    }
                }
                Chip {
                    c: panel.c
                    text: "⚄ Vary"
                    onClicked: {
                        panel.started()
                        panel.edit(Presets.vary(panel.synth, 0.12))
                        panel.finished()
                        if (!panel.playing) hearSoon.restart()
                    }
                }
            }

            Flow {
                id: knobs
                Layout.fillWidth: true
                spacing: 8
                // Each knob's share of the row, so More's eight still fit on one line in a wide window (from ~1340)
                readonly property int count: panel.more ? 8 : 5
                readonly property real knobWidth: Math.max(74, Math.min(84, (width - spacing * (count - 1)) / count))
                readonly property bool oneRow: knobWidth * count + spacing * (count - 1) <= width
                Repeater {
                    model: [
                        { k: "wave", label: "Wave", from: "Smooth", to: "Buzzy", reset: 0.67 },
                        { k: "length", label: "Length", from: "Short", to: "Long", reset: 0.5 },
                        { k: "width", label: "Width", from: "Thin", to: "Wide", reset: 0.3 },
                        { k: "motion", label: "Motion", from: "Still", to: "Wobbly", reset: 0 },
                        { k: "bite", label: "Bite", from: "Clean", to: "Snappy", reset: 0.3 },
                        { k: "sub", label: "Sub", from: "None", to: "Deep", reset: 0, more: true },
                        { k: "resonance", label: "Resonance", from: "Soft", to: "Ringing", reset: 0.2, more: true },
                        { k: "glide", label: "Glide", from: "None", to: "Slow", reset: 0, more: true }
                    ]
                    delegate: Knob {
                        required property var modelData
                        visible: !modelData.more || panel.more
                        width: knobs.knobWidth
                        // Two rows (More in a narrower window) fit the panel's height only a little smaller
                        size: knobs.oneRow ? 50 : 44
                        topPad: knobs.oneRow ? 8 : 0
                        c: panel.c
                        label: modelData.label; from: modelData.from; to: modelData.to; reset: modelData.reset
                        value: panel.synth ? panel.synth[modelData.k] : 0
                        onStarted: panel.started()
                        onFinished: panel.finished()
                        onMoved: v => panel.change(modelData.k, v)
                    }
                }
            }
            Item { Layout.fillHeight: true }
            // The foot: More (or Less), and with More the octave and mono beside it
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Text {
                    Layout.rightMargin: 12
                    text: panel.more ? "Less" : "More: sub, resonance, glide, octave, mono"
                    font.family: panel.c.font; font.pixelSize: Theme.size.small
                    color: moreHover.hovered ? panel.c.accent : panel.c.faint
                    HoverHandler { id: moreHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: panel.more = !panel.more }
                }
                Chip { visible: panel.more; c: panel.c; text: "−"; onClicked: panel.change("octave", Math.max(-3, panel.synth.octave - 1)) }
                Text {
                    visible: panel.more
                    Layout.preferredWidth: 76
                    horizontalAlignment: Text.AlignHCenter
                    text: "Octave " + (panel.synth && panel.synth.octave > 0 ? "+" : "") + (panel.synth ? panel.synth.octave : 0)
                    font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.text
                }
                Chip { visible: panel.more; c: panel.c; text: "+"; onClicked: panel.change("octave", Math.min(3, panel.synth.octave + 1)) }
                Chip {
                    visible: panel.more
                    c: panel.c
                    text: panel.synth && panel.synth.mono ? "Mono" : "Poly"
                    on: panel.synth ? panel.synth.mono : false
                    onClicked: panel.change("mono", !panel.synth.mono)
                }
                Item { Layout.fillWidth: true }
            }
        }
    }
}
