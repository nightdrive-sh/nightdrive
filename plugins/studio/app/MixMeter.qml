import QtQuick
import qs
import "mix.js" as Mix

// A level meter, a thin horizontal bar: a track's loudest sample in the last ~30 ms (the engine's pos events, #5322),
// on a dB scale (mix.js), eased between two events so it doesn't flicker; the theme's ok colour,
// warning in the top 6 dB and danger at 0 dB, where the sound clips.
Item {
    id: m
    required property QtObject c
    property real peak: 0
    readonly property real level: Mix.meter(peak)
    implicitHeight: 4

    Rectangle { anchors.fill: parent; radius: height / 2; color: Qt.rgba(1, 1, 1, 0.07) }
    Rectangle {
        id: bar
        height: parent.height; radius: height / 2
        width: parent.width * m.level
        color: m.level >= 0.999 ? m.c.danger : m.level > 1 - 6 / Mix.FLOOR_DB ? m.c.warning : m.c.ok
        opacity: 0.85
        Behavior on width { NumberAnimation { duration: 90 } }
    }
}
