import QtQuick
import QtQuick.Layouts
import qs
import "presets.js" as Presets
import "synthrows.js" as Rows

// The synth's page (#5364): its sound by what is heard rather than by its circuits. One note's life runs left to right
// (the key down, the key up, its tail), the sound itself on top, and under it a row for each thing heard: Loudness,
// Brightness, Pitch, Tone and Width, each a curve over the note with its own wobble (the LFO, per row: tremolo on the
// loudness, a wah on the brightness, vibrato on the pitch, a drift on the width). A row is picked to turn: its knobs
// under the rows, numbered as a MIDI keyboard's 1–8, which turn them (Recorder.qml), a Launchkey's ▲ ▼ picking the row.
// The presets at the left set the whole sound (the macros of presets.js, every row knob back where they put it); at the
// right how it answers the hands (PlayingColumn.qml). Each change is heard: a short note plays after it unless the song
// is playing. The FM synth keeps its own panel (FmPanel.qml).
Item {
    id: page
    required property QtObject c
    property var synth: null
    property bool playing: false
    property var ghosts: ({})               // where a MIDI keyboard's uncaught knobs are, by control (Recorder.qml)
    property int row: 0                     // the picked row
    objectName: "synthRows"
    clip: true
    signal edit(var changes)
    signal started()
    signal finished()
    signal audition()
    signal pickRow(int i)

    readonly property var m: synth ? Rows.mapped(synth) : null
    readonly property var knobsAt: m ? Rows.knobsOf(m) : ({})
    readonly property var presetAt: synth ? Rows.presetKnobs(synth) : ({})
    readonly property var rowNow: Rows.ROWS[Math.max(0, Math.min(Rows.ROWS.length - 1, row))]
    readonly property bool narrow: width < 980
    readonly property int presetsWidth: narrow ? 100 : 130
    readonly property int labelW: narrow ? 84 : 124
    readonly property int sideW: narrow ? 140 : 150
    // Its narrowest: the presets, a row's label, six knobs and the Playing column; under that the panel scrolls sideways
    readonly property int minWidth: 100 + 14 + 84 + 6 * 52 + 14 + 140

    function change(k, v) {
        const o = {}
        o[k] = synth ? Rows.keep(synth, k, v) : v
        edit(o)
        if (!playing) hearSoon.restart()
    }
    Timer { id: hearSoon; interval: 120; onTriggered: page.audition() }

    readonly property var nearest: synth ? Presets.nearest(synth, Presets.LIST, Presets.MACROS, "synth") : ({ name: "", exact: false })
    readonly property bool exact: nearest.exact && !(synth && Rows.turned(synth))
    function indexOf(name) {
        for (let i = 0; i < Presets.LIST.length; i++) if (Presets.LIST[i].name === name) return i
        return -1
    }

    RowLayout {
        anchors.fill: parent
        spacing: page.narrow ? 14 : 18

        PresetList {
            Layout.preferredWidth: page.presetsWidth
            Layout.fillHeight: true
            label: "synth"
            c: page.c
            names: Presets.LIST.map(p => p.name)
            current: page.exact ? page.indexOf(page.nearest.name) : -1
            near: page.exact ? -1 : page.indexOf(page.nearest.name)
            onPicked: i => {
                // A whole sound: the preset's macros, and every row knob back where they put it
                const o = JSON.parse(JSON.stringify(Presets.LIST[i].synth))
                for (const k of Rows.ROW_KEYS) o[k] = null
                page.started()
                page.edit(o)
                page.finished()
                if (!page.playing) hearSoon.restart()
            }
        }

        // The note's life: when it is, the sound, the rows, and the picked row's knobs under them
        Item {
            id: life
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property real laneW: width - page.labelW
            readonly property int knobsH: 92
            readonly property int timeH: 18
            readonly property int scopeH: Math.max(28, Math.min(48, (height - knobsH - timeH) * 0.18))
            // The rows apart from each other, so each reads as its own (#5364: Jari found them packed)
            readonly property int rowGap: page.narrow ? 4 : 8
            readonly property real rowH: (height - knobsH - timeH - scopeH - 10 - rowGap * (Rows.ROWS.length - 1)) / Rows.ROWS.length

            // When: the key down and up, over the lanes
            Item {
                x: page.labelW; width: life.laneW; height: life.timeH
                Text { x: 2; text: "▼ key down"; font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint }
                Text { x: life.laneW / 2 + 3; text: "▲ key up"; font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint }
                Chip {
                    anchors.right: parent.right; y: -4
                    c: page.c
                    text: "⚄ Vary"
                    onClicked: {
                        page.started()
                        page.edit(Rows.vary(page.synth, 0.1))
                        page.finished()
                        if (!page.playing) hearSoon.restart()
                    }
                }
            }
            // The sound itself
            Item {
                y: life.timeH; width: life.width; height: life.scopeH
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: page.labelW - 8; elide: Text.ElideRight
                    text: "The sound"
                    font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: page.c.text
                }
                RowLane { x: page.labelW; width: life.laneW; height: parent.height; c: page.c; m: page.m; scope: true }
            }
            Column {
                y: life.timeH + life.scopeH + 6
                width: life.width
                spacing: life.rowGap
                Repeater {
                    model: Rows.ROWS
                    delegate: Rectangle {
                        id: lane
                        required property var modelData
                        required property int index
                        readonly property bool on: index === page.row
                        objectName: "row:" + modelData.name
                        width: life.width; height: life.rowH
                        radius: 8
                        color: on ? Qt.rgba(1, 1, 1, 0.05) : hover.hovered ? Qt.rgba(1, 1, 1, 0.025) : "transparent"
                        border.color: on ? page.c.primary : "transparent"; border.width: 1.5
                        Rectangle { x: 8; y: lane.height >= 34 && !page.narrow ? 9 : lane.height / 2 - 4; width: 8; height: 8; radius: 4; color: lane.modelData.colour }
                        Text {
                            x: 22; y: lane.height >= 34 && !page.narrow ? 3 : lane.height / 2 - 9
                            width: page.labelW - 26; elide: Text.ElideRight
                            text: lane.modelData.name
                            font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                            color: lane.on ? page.c.title : page.c.text
                        }
                        Text {
                            visible: lane.height >= 34 && !page.narrow
                            x: 22; y: 20; width: page.labelW - 26; elide: Text.ElideRight
                            text: page.m ? lane.modelData.summary(page.m) : ""
                            font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint
                        }
                        RowLane {
                            x: page.labelW; y: 3; width: life.laneW - 4; height: parent.height - 6
                            c: page.c; m: page.m; row: lane.modelData.id; colour: lane.modelData.colour; picked: lane.on
                        }
                        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: page.pickRow(lane.index) }
                    }
                }
            }
            // The picked row's knobs, numbered as the keyboard's
            Item {
                id: knobRow
                anchors.bottom: parent.bottom
                width: life.width; height: life.knobsH
                Text {
                    y: 30; width: page.labelW - 8; elide: Text.ElideRight
                    text: page.rowNow.name
                    font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: page.c.title
                }
                Text {
                    y: 48
                    text: "row " + (page.row + 1) + " of " + Rows.ROWS.length
                    font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint
                }
                Row {
                    x: page.labelW; width: life.laneW
                    Repeater {
                        model: page.rowNow.knobs
                        delegate: Item {
                            id: cell
                            required property var modelData
                            required property int index
                            width: Math.min(96, life.laneW / Math.max(6, page.rowNow.knobs.length))
                            height: knobRow.height
                            Knob {
                                id: kn
                                width: parent.width
                                c: page.c
                                size: 40
                                label: cell.modelData.label
                                value: page.synth ? Rows.value(page.synth, cell.modelData.k, page.knobsAt) : 0
                                reset: page.presetAt[cell.modelData.k] !== undefined ? page.presetAt[cell.modelData.k] : 0
                                fill: page.rowNow.colour
                                centred: cell.modelData.centred === true
                                ghost: page.ghosts[cell.modelData.k] !== undefined ? page.ghosts[cell.modelData.k] : -1
                                tip: page.m ? cell.modelData.text(page.m) : ""
                                onStarted: page.started()
                                onFinished: page.finished()
                                onMoved: v => page.change(cell.modelData.k, v)
                            }
                            // Its number on a MIDI keyboard
                            Rectangle {
                                x: parent.width / 2 - 20 - 9; y: 2
                                width: 16; height: 16; radius: 8
                                color: page.c.sel; border.color: page.c.line
                                Text {
                                    anchors.centerIn: parent
                                    text: cell.index + 1
                                    font.family: page.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
                                    color: page.c.title
                                }
                            }
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: kn.implicitHeight + 1
                                width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                text: page.m ? cell.modelData.text(page.m) : ""
                                font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint
                            }
                        }
                    }
                }
            }
        }

        PlayingColumn {
            Layout.preferredWidth: page.sideW
            Layout.fillHeight: true
            c: page.c
            synth: page.synth
            oneVoice: page.m ? page.m.unison === 1 : false
            onChange: (k, v) => {
                page.started()
                page.change(k, v)
                page.finished()
            }
        }
    }
}
