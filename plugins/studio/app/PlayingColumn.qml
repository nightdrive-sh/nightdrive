import QtQuick
import qs

// The synth page's right column (#5364): how the sound answers the hands rather than how it sounds. Harder playing
// makes it louder and brighter (each can be turned off: every note then as if played at 100), the mod wheel adds
// vibrato, brightness or width, and the notes: Poly or Mono, the octave. The rows' knobs are on their left.
Rectangle {
    id: col
    required property QtObject c
    property var synth: null
    property bool oneVoice: false           // Wider only spreads a stack of voices: with one it adds nothing
    signal change(string k, var v)
    objectName: "playingColumn"
    radius: 10
    color: Qt.rgba(1, 1, 1, 0.03)

    component Heading: Text {
        font.family: col.c.font; font.pixelSize: Theme.size.small; color: col.c.text
    }

    Column {
        x: 12; y: 10; width: parent.width - 24
        spacing: 6
        Text {
            text: "PLAYING"
            font.family: col.c.font; font.pixelSize: Theme.size.small; font.letterSpacing: 1
            font.weight: Theme.weight.demibold; color: col.c.faint
        }
        Heading { text: "Harder makes it" }
        Flow {
            width: parent.width; spacing: 5
            Chip { c: col.c; text: "Louder"; on: col.synth ? col.synth.velLoud !== false : true
                   onClicked: col.change("velLoud", !on) }
            Chip { c: col.c; text: "Brighter"; on: col.synth ? col.synth.velBright !== false : true
                   onClicked: col.change("velBright", !on) }
        }
        Item { width: 1; height: 2 }
        Heading { text: "Mod wheel" }
        Flow {
            width: parent.width; spacing: 5
            Repeater {
                model: ["Vibrato", "Brighter", "Wider"]
                delegate: Chip {
                    required property string modelData
                    required property int index
                    c: col.c; text: modelData
                    on: (col.synth && col.synth.wheel ? col.synth.wheel : 0) === index
                    onClicked: col.change("wheel", index)
                }
            }
        }
        Text {
            objectName: "wheelNeedsVoices"
            visible: col.oneVoice && col.synth && col.synth.wheel === 2
            width: parent.width; wrapMode: Text.WordWrap
            text: "Wider needs 2+ voices (Width row)"
            font.family: col.c.font; font.pixelSize: Theme.size.small; color: col.c.faint
        }
        Item { width: 1; height: 2 }
        Heading { text: "Notes" }
        Flow {
            width: parent.width; spacing: 5
            Chip { c: col.c; text: "Poly"; on: col.synth ? !col.synth.mono : true; onClicked: col.change("mono", false) }
            Chip { c: col.c; text: "Mono"; on: col.synth ? !!col.synth.mono : false; onClicked: col.change("mono", true) }
        }
        Row {
            spacing: 4
            Chip { id: down; c: col.c; text: "−"
                   onClicked: col.change("octave", Math.max(-3, (col.synth ? col.synth.octave : 0) - 1)) }
            Text {
                width: 62; height: down.height
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                text: "Octave " + (col.synth && col.synth.octave > 0 ? "+" : "") + (col.synth ? col.synth.octave : 0)
                font.family: col.c.font; font.pixelSize: Theme.size.body; color: col.c.text
            }
            Chip { c: col.c; text: "+"
                   onClicked: col.change("octave", Math.min(3, (col.synth ? col.synth.octave : 0) + 1)) }
        }
    }
}
