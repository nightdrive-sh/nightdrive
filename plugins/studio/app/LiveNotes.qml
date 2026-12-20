import QtQuick

// The notes being recorded, drawn in the roll as they are played (#5379): each from the grid's start it will have,
// its end following the playhead while the key or pad is held, as a note of the track's colour. Let go, it is written
// into the song (Recorder.qml) and the roll's canvas draws it from then on. A note held as the loop comes round runs to
// the loop's end, where the recorded one is cut.
Item {
    id: ln
    property var notes: []                   // Recorder.live, only the shown track's
    required property Canvas canvas          // RollCanvas: rowOf, rowH, ppb
    property real beat: 0                    // the playhead as drawn
    property real grid: 0.25
    property real end: 0                     // where the loop (or the song) plays round
    property color color: "white"

    Repeater {
        model: ln.notes
        Rectangle {
            required property var modelData
            readonly property int row: ln.canvas.rowOf(modelData.key)
            // Well behind where it went down: the loop came round meanwhile
            readonly property real to: ln.beat < modelData.from - 0.5 ? ln.end : ln.beat
            readonly property real len: Math.max(ln.grid, to - modelData.t)
            visible: row >= 0
            x: modelData.t * ln.canvas.ppb
            y: row * ln.canvas.rowH + 1
            width: Math.max(3, len * ln.canvas.ppb - 1)
            height: ln.canvas.rowH - 2
            radius: Math.min(4, width / 2, height / 2)
            color: Qt.rgba(ln.color.r, ln.color.g, ln.color.b, 0.45 + 0.55 * (modelData.vel === undefined ? 100 : modelData.vel) / 127)
        }
    }
}
