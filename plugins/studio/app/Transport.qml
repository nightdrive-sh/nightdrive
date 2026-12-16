import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "music.js" as Music

// The bar over the roll: play and record, where the song is, its tempo, the grid the pencil snaps to and the scale it
// draws in; on the right the song's own buttons. As high as the sidebar's title, so the two line up. Its controls are
// the kit's large size (36 high), as the song's buttons on the right (#5277, #5308), and nothing moves while it plays:
// Play is as wide as Stop and the position keeps one width.
Item {
    id: bar
    objectName: "transport"
    required property QtObject c
    property var project: null
    property real beat: 0
    property bool playing: false
    property bool recording: false
    property bool canRecord: false
    property bool metronome: false
    property real metronomeVolume: 0.6
    property real grid: 0.25
    property real peak: 0
    // For checks and pictures (IPC showPlaying): the bar drawn as if playing at previewBeat, with no engine to play
    property bool previewPlaying: false
    property real previewBeat: 0
    readonly property bool shownPlaying: playing || previewPlaying
    readonly property real shownBeat: previewPlaying && !playing ? previewBeat : beat
    signal play()
    signal stop()
    signal restart()
    signal record()
    signal toggleMetronome()
    signal setMetronomeVolume(real volume)
    signal setTempo(real bpm)
    signal setGrid(real beats)
    signal openScale()
    signal openSettings()
    signal openSongs()
    signal exportSong()
    signal undo()
    signal redo()

    readonly property int bpb: project ? project.beatsPerBar : 4
    readonly property var scale: project && project.scale ? project.scale : { root: 0, mode: "chromatic" }
    // A narrow window (720) drops what has keys of its own (the grid: 1–4, then undo and redo) or can go: the meter,
    // then the position and Export's word, so the song's buttons stay on the bar
    readonly property bool narrow: width < 900
    readonly property bool tight: width < 600

    // Play's two states measured, never shown: the button takes the wider, so Stop doesn't push what follows
    AppButton { id: playMeasure; visible: false; c: bar.c; large: true; strong: true; glyph: "play"; label: "Play" }
    AppButton { id: stopMeasure; visible: false; c: bar.c; large: true; strong: true; glyph: "square"; label: "Stop" }
    // The position's widest likely value (bar 100 and on still fits a few pixels' slack): with figures of one width
    // (tnum) the readout keeps its place as the beats tick
    TextMetrics { id: posMeasure; text: "888.8"; font.family: bar.c.font; font.pixelSize: Theme.size.large; font.features: { "tnum": 1 } }

    // Each control's x, for checks that nothing moves between Play and Stop
    function layout() {
        const out = {}
        for (let i = 0; i < row.children.length; i++) {
            const k = row.children[i]
            if (k.visible && k.objectName) out[k.objectName] = Math.round(k.x)
        }
        return out
    }

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 14
        spacing: 10

        AppButton {
            objectName: "play"
            Layout.preferredWidth: Math.ceil(Math.max(playMeasure.fullWidth, stopMeasure.fullWidth))
            c: bar.c
            large: true
            glyph: bar.shownPlaying ? "square" : "play"
            label: bar.shownPlaying ? "Stop" : "Play"
            strong: true
            tip: bar.shownPlaying ? "Stop (twice: silence everything)" : "Play from the marker"
            keys: "Space"
            tipAlign: "left"
            onClicked: bar.playing ? bar.stop() : bar.play()
        }
        // The kit's icon buttons at the large buttons' height, their glyph as AppBarButton large's (16)
        AppIconButton {
            objectName: "restart"
            implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
            c: bar.c
            glyph: "skip-back"
            tip: "Play from the start (or the loop's start)"
            keys: "⏎"
            onClicked: bar.restart()
        }
        AppIconButton {
            objectName: "record"
            visible: bar.canRecord
            implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
            c: bar.c
            glyph: "circle"
            glyphColor: bar.recording ? bar.c.danger : bar.c.dim
            tip: bar.recording ? "Stop recording" : "Record the MIDI keyboard into the track"
            keys: "r"
            onClicked: bar.record()
        }
        // The metronome (#5300): lit while on; the wheel over it sets its volume, which its tip tells
        AppIconButton {
            objectName: "metronome"
            implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
            c: bar.c
            glyph: "metronome"
            picked: bar.metronome
            glyphColor: bar.metronome ? bar.c.accent : bar.c.dim
            tip: (bar.metronome ? "Metronome off" : "Metronome: a click on each beat while playing")
                 + " (scroll: volume " + Math.round(bar.metronomeVolume * 100) + "%)"
            keys: "c"
            onClicked: bar.toggleMetronome()
            // Only up or down: a sideways swipe (y 0) changes nothing
            WheelHandler {
                onWheel: w => w.angleDelta.y !== 0 && bar.setMetronomeVolume(Math.round(Math.max(0.1, Math.min(1, bar.metronomeVolume + (w.angleDelta.y > 0 ? 0.1 : -0.1))) * 10) / 10)
            }
        }
        // Where the song is: bar and beat
        Text {
            objectName: "position"
            visible: !bar.tight
            Layout.preferredWidth: Math.ceil(posMeasure.advanceWidth)
            text: (Math.floor(bar.shownBeat / bar.bpb) + 1) + "." + (Math.floor(bar.shownBeat % bar.bpb) + 1)
            font.family: bar.c.font; font.pixelSize: Theme.size.large; font.features: { "tnum": 1 }
            color: bar.shownPlaying ? bar.c.title : bar.c.dim
        }
        // Tempo: drag up or down, or scroll
        // As high as the buttons, its figures of one width so a new tempo doesn't jitter the words
        Rectangle {
            objectName: "tempo"
            Layout.preferredWidth: 100; Layout.preferredHeight: 36
            radius: 8
            color: tempoArea.containsMouse ? bar.c.hover : "transparent"
            border.color: bar.c.line
            Text {
                anchors.centerIn: parent
                text: (bar.project ? Math.round(bar.project.tempo) : 0) + " BPM"
                font.family: bar.c.font; font.pixelSize: Theme.size.body; font.features: { "tnum": 1 }; color: bar.c.text
            }
            MouseArea {
                id: tempoArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.SizeVerCursor
                property real y0: 0
                property real t0: 0
                onPressed: m => { y0 = m.y; t0 = bar.project.tempo }
                onPositionChanged: m => { if (pressed) bar.setTempo(Math.round(Math.max(40, Math.min(240, t0 + (y0 - m.y) / 3)))) }
                onWheel: w => bar.setTempo(Math.max(40, Math.min(240, Math.round(bar.project.tempo) + (w.angleDelta.y > 0 ? 1 : -1))))
            }
        }
        // The level meter: a thin bar that shows what plays is heard, and warns before it's too loud
        Rectangle {
            objectName: "meter"
            visible: !bar.narrow
            Layout.preferredWidth: 46; Layout.preferredHeight: 4
            radius: 2
            color: Qt.rgba(1, 1, 1, 0.08)
            Rectangle {
                width: parent.width * Math.min(1, bar.peak); height: parent.height; radius: 2
                color: bar.peak > 0.95 ? bar.c.danger : bar.c.dim
                Behavior on width { NumberAnimation { duration: 60 } }
            }
        }

        Item { visible: !bar.narrow; Layout.preferredWidth: 8 }
        Text { objectName: "gridLabel"; visible: !bar.narrow; text: "Grid"; font.family: bar.c.font; font.pixelSize: Theme.size.small; color: bar.c.faint }
        Repeater {
            model: Music.GRIDS.slice(0, 4)
            delegate: Chip {
                required property var modelData
                objectName: "grid" + index
                required property int index
                visible: !bar.narrow
                large: true
                c: bar.c
                text: modelData.name
                on: Math.abs(bar.grid - modelData.beats) < 1e-6
                onClicked: bar.setGrid(modelData.beats)
            }
        }
        Item { Layout.preferredWidth: 8 }
        Chip {
            objectName: "scale"
            large: true
            c: bar.c
            text: bar.scale.mode === "chromatic" ? "All notes" : Music.NAMES[bar.scale.root] + " " + Music.scaleOf(bar.scale.mode).name.toLowerCase()
            on: bar.scale.mode !== "chromatic"
            onClicked: bar.openScale()
        }

        Item { Layout.fillWidth: true }

        // The song's buttons at the kit's header size, as Notes' and Mail's bars (AppBarButton large, AppButton large),
        // close together as theirs. A tight bar drops undo and redo, which have their keys, so Songs and Export stay
        Row {
            objectName: "songButtons"
            spacing: 2
            AppBarButton { visible: !bar.tight; large: true; c: bar.c; glyph: "undo-2"; tip: "Undo"; keys: "⌘Z"; tipAlign: "right"; onClicked: bar.undo() }
            AppBarButton { visible: !bar.tight; large: true; c: bar.c; glyph: "redo-2"; tip: "Redo"; keys: "⌘⇧Z"; tipAlign: "right"; onClicked: bar.redo() }
            AppBarButton { large: true; c: bar.c; glyph: "sliders-horizontal"; tip: "Song: name, tempo, length, reverb and delay"; keys: "⌘,"; tipAlign: "right"; onClicked: bar.openSettings() }
            AppBarButton { large: true; c: bar.c; glyph: "folder-open"; tip: "Songs"; keys: "⌘O"; tipAlign: "right"; onClicked: bar.openSongs() }
            AppBarButton { visible: bar.tight; large: true; c: bar.c; glyph: "download"; tip: "Export: save the song as a WAV file"; keys: "⌘E"; tipAlign: "right"; onClicked: bar.exportSong() }
            Item { visible: !bar.tight; width: 6; height: 1 }
            AppButton { visible: !bar.tight; large: true; c: bar.c; glyph: "download"; label: "Export"; tip: "Save the song as a WAV file"; keys: "⌘E"; onClicked: bar.exportSong() }
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: bar.c.divider }
}
