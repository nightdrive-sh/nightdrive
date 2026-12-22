import QtQuick
import QtQuick.Layouts
import qs
import "presets.js" as Presets
import "synthrows.js" as Rows
import "wavesteps.js" as Steps

// The synth's page (#5364): its sound by what is heard rather than by its circuits. On top the sound itself over one
// note's life (the key down, the key up, its tail: SoundScope.qml), under it a tile for each thing heard: Loudness,
// Brightness, Pitch, Tone and Width (SynthTile.qml), each with at most eight knobs, its own wobble among them (tremolo on
// the loudness, a wah on the brightness, vibrato on the pitch, a drift on the width). Every knob is in sight; the picked
// tile's turn with a MIDI keyboard's knobs 1–8 in reading order (Recorder.qml), a Launchkey's ▲ ▼ picking the tile,
// and its curve is drawn over the sound, with points on it to drag (CurveHandles.qml). The presets at the left set the whole sound (the macros of presets.js, every
// knob back where they put it); at the right how it answers the hands (PlayingColumn.qml). Each change is heard: a short
// note plays after it unless the song is playing. The FM synth keeps its own panel (FmPanel.qml).
Item {
    id: page
    required property QtObject c
    property var synth: null
    property string sound: ""               // whose synth it is (BottomPanel.qml): a drag on the curve ends when it changes
    property bool playing: false
    property var touched: ({})              // the controls a touched hardware knob turns (Recorder.qml, #5424)
    property var ghosts: ({})               // where a MIDI keyboard's uncaught knobs are, by control (Recorder.qml)
    property int row: 0                     // the picked tile (Recorder.qml synthRow)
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
    readonly property int sideW: narrow ? 140 : 150
    // Its narrowest: the presets, the widest tile (four knobs) and the Playing column; under that the panel scrolls sideways
    readonly property int minWidth: 100 + 14 + 4 * 54 + 20 + 10 + 14 + 140

    function change(k, v) { const o = {}; o[k] = v; changeAll(o) }
    // Several knobs at once, by key: a point on the curve may turn two (CurveHandles.qml)
    function changeAll(knobs) {
        const o = {}
        for (const k in knobs) o[k] = synth ? Rows.keep(synth, k, knobs[k]) : knobs[k]
        edit(o)
        if (!playing) hearSoon.restart()
    }
    // Wave or Shift's step: one change, which may move both (a new wave keeps the shift's target, wavesteps.js)
    function stepTo(k, i) {
        if (!synth) return
        edit(Steps.set(synth, k, i))
        if (!playing) hearSoon.restart()
    }
    // The picked tile scrolled into sight where the tiles scroll (a narrow window): a keyboard's ▲ ▼ picks a tile the
    // hand can't see otherwise, and its knobs are what the keyboard turns
    function showRow() {
        const t = tileRep.itemAt(row), f = tiles.flick
        if (!t || !tiles.canScroll) return
        const top = flow.y + t.y, bottom = top + t.height
        if (top < f.contentY) f.contentY = top
        else if (bottom > f.contentY + f.height) f.contentY = Math.min(bottom - f.height, f.contentHeight - f.height)
    }
    onRowChanged: Qt.callLater(showRow)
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

        // The sound on top, the picked tile's curve over it, and under it the tiles, every knob in sight
        ColumnLayout {
            id: mid
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 6

            // When: the key down and up, over the picture
            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 18
                Text { x: 2; text: "▼ key down"; font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint }
                Text { x: mid.width / 2 + 3; text: "▲ key up"; font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint }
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
            // The sound itself, as big as the room left over the tiles
            Rectangle {
                objectName: "theSound"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 72
                radius: 8
                color: Qt.rgba(1, 1, 1, 0.02)
                SoundScope {
                    id: scope
                    anchors.fill: parent
                    c: page.c; m: page.m
                    overlay: page.rowNow.id; colour: page.rowNow.colour
                }
                // At the right: a loudness's points are at the left's top
                Text {
                    anchors.right: parent.right; anchors.rightMargin: 8; y: 4
                    text: "The sound" + (scopeNote.length ? " · " + scopeNote : "")
                    readonly property string scopeNote: ["loud", "bright", "pitch"].indexOf(page.rowNow.id) >= 0 ? page.rowNow.name.toLowerCase() : ""
                    font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.faint
                }
                // The curve's points, dragged to turn the picked tile's knobs (#5370)
                CurveHandles {
                    objectName: "curveHandles"
                    anchors.fill: parent
                    c: page.c; m: page.m
                    sound: page.sound
                    curve: page.rowNow.id; colour: page.rowNow.colour
                    presetAt: page.presetAt
                    total: scope.total; hold: scope.hold
                    onStarted: page.started()
                    onFinished: page.finished()
                    onChange: knobs => page.changeAll(knobs)
                }
            }
            // The tiles: all on one line in a wide window, else wrapped, scrolling once past the room
            VScroll {
                id: tiles
                Layout.fillWidth: true
                // From the page's height, which its parent sets, not the column's own: that would hold the column at its
                // height and never let it shrink with the window
                Layout.preferredHeight: Math.min(flow.height + 1, page.height - 18 - 72 - mid.spacing * 2)
                c: page.c
                Flow {
                    id: flow
                    width: tiles.contentWidth
                    spacing: 8
                    // Each tile's knob as wide as lets every tile share one line, within reason; narrower than that they wrap
                    readonly property real knobW: Math.max(54, Math.min(72,
                        Math.floor((width - Rows.ROWS.length * 20 - (Rows.ROWS.length - 1) * spacing) / Rows.allColumns())))
                    Repeater {
                        id: tileRep
                        model: Rows.ROWS
                        delegate: SynthTile {
                            required property var modelData
                            required property int index
                            c: page.c
                            row: modelData
                            synth: page.synth
                            m: page.m
                            knobsAt: page.knobsAt
                            presetAt: page.presetAt
                            ghosts: page.ghosts
                            touched: page.touched
                            picked: index === page.row
                            wheel: !tiles.canScroll
                            knobW: flow.knobW
                            onPick: if (page.row !== index) page.pickRow(index)
                            onStarted: page.started()
                            onFinished: page.finished()
                            onChange: (k, v) => page.change(k, v)
                            onStepTo: (k, i) => page.stepTo(k, i)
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
