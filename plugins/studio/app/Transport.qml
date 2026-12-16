import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "music.js" as Music

// The bar over the roll: play and record, where the song is, its tempo, the grid the pencil snaps to and the scale it
// draws in; on the right the song's own buttons. As high as the sidebar's title, so the two line up.
Item {
    id: bar
    required property QtObject c
    property var project: null
    property real beat: 0
    property bool playing: false
    property bool recording: false
    property bool canRecord: false
    property real grid: 0.25
    property real peak: 0
    signal play()
    signal stop()
    signal restart()
    signal record()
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

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 14
        spacing: 10

        AppButton {
            c: bar.c
            glyph: bar.playing ? "square" : "play"
            label: bar.playing ? "Stop" : "Play"
            strong: true
            tip: bar.playing ? "Stop (twice: silence everything)" : "Play from the marker"
            keys: "Space"
            tipAlign: "left"
            onClicked: bar.playing ? bar.stop() : bar.play()
        }
        AppIconButton {
            c: bar.c
            glyph: "skip-back"
            tip: "Play from the start (or the loop's start)"
            keys: "⏎"
            onClicked: bar.restart()
        }
        AppIconButton {
            visible: bar.canRecord
            c: bar.c
            glyph: "circle"
            glyphColor: bar.recording ? bar.c.danger : bar.c.dim
            tip: bar.recording ? "Stop recording" : "Record the MIDI keyboard into the track"
            keys: "r"
            onClicked: bar.record()
        }
        // Where the song is: bar and beat
        Text {
            visible: !bar.tight
            Layout.preferredWidth: 58
            text: (Math.floor(bar.beat / bar.bpb) + 1) + "." + (Math.floor(bar.beat % bar.bpb) + 1)
            font.family: bar.c.font; font.pixelSize: 15
            color: bar.playing ? bar.c.title : bar.c.dim
        }
        // Tempo: drag up or down, or scroll
        Rectangle {
            Layout.preferredWidth: 86; Layout.preferredHeight: 28
            radius: 6
            color: tempoArea.containsMouse ? bar.c.hover : "transparent"
            border.color: bar.c.line
            Text {
                anchors.centerIn: parent
                text: (bar.project ? Math.round(bar.project.tempo) : 0) + " BPM"
                font.family: bar.c.font; font.pixelSize: 12; color: bar.c.text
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
        Text { visible: !bar.narrow; text: "Grid"; font.family: bar.c.font; font.pixelSize: 11; color: bar.c.faint }
        Repeater {
            model: Music.GRIDS.slice(0, 4)
            delegate: Chip {
                required property var modelData
                visible: !bar.narrow
                c: bar.c
                text: modelData.name
                on: Math.abs(bar.grid - modelData.beats) < 1e-6
                onClicked: bar.setGrid(modelData.beats)
            }
        }
        Item { Layout.preferredWidth: 8 }
        Chip {
            c: bar.c
            text: bar.scale.mode === "chromatic" ? "All notes" : Music.NAMES[bar.scale.root] + " " + Music.scaleOf(bar.scale.mode).name.toLowerCase()
            on: bar.scale.mode !== "chromatic"
            onClicked: bar.openScale()
        }

        Item { Layout.fillWidth: true }

        // The song's buttons at the kit's header size, as Notes' and Mail's bars (AppBarButton large, AppButton large),
        // close together as theirs. A tight bar drops undo and redo, which have their keys, so Songs and Export stay
        Row {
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
