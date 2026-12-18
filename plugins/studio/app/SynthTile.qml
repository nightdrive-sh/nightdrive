import QtQuick
import qs
import "synthrows.js" as Rows

// One group of the synth's page (#5364): a thing heard (Loudness, Brightness, Pitch, Tone, Width) as a tile of at most
// eight knobs in two lines, as a synth's front panel has them, every tile in sight at once. The picked one is framed and
// its knobs numbered as a MIDI keyboard's 1–8, which turn them (Recorder.qml); a click on the tile, or turning one of
// its knobs, picks it, and a Launchkey's ▲ ▼ step through them.
Rectangle {
    id: tile
    required property QtObject c
    required property var row               // its synthrows.js ROWS entry
    property var synth: null
    property var m: null                    // the mapped setting, for the knobs' values in words
    property var knobsAt: ({})              // where each knob stands (synthrows.js knobsOf)
    property var presetAt: ({})             // where a double click puts it back (synthrows.js presetKnobs)
    property var touched: ({})
    property var ghosts: ({})
    property bool picked: false
    property bool wheel: true               // the knobs take the wheel unless the tiles scroll
    property real knobW: 60
    signal pick()
    signal started()
    signal finished()
    signal change(string k, real v)

    readonly property int cols: Rows.tileColumns(row)
    readonly property int pad: 10
    objectName: "tile:" + row.name
    width: cols * knobW + pad * 2
    height: grid.y + grid.height + 8
    radius: 10
    // The picked one only framed, its ground as the others' (Jari: the frame is enough)
    color: !picked && hover.hovered ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.025)
    border.color: picked ? c.primary : "transparent"; border.width: 1.5

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: tile.pick() }

    Rectangle { x: tile.pad; y: 13; width: 8; height: 8; radius: 4; color: tile.row.colour }
    Text {
        id: name
        x: tile.pad + 14; y: 8
        text: tile.row.name
        font.family: tile.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: tile.picked ? tile.c.title : tile.c.text
    }
    Text {
        x: name.x + name.width + 8; y: 10
        width: tile.width - x - tile.pad; elide: Text.ElideRight
        text: tile.m ? tile.row.summary(tile.m) : ""
        font.family: tile.c.font; font.pixelSize: Theme.size.small; color: tile.c.faint
    }

    Grid {
        id: grid
        x: tile.pad; y: 32
        columns: tile.cols
        rowSpacing: 2
        Repeater {
            model: tile.row.knobs
            delegate: Item {
                id: cell
                required property var modelData
                required property int index
                width: tile.knobW
                height: kn.implicitHeight + 15
                Knob {
                    id: kn
                    width: parent.width
                    c: tile.c
                    size: 34
                    wheel: tile.wheel
                    label: cell.modelData.label
                    value: tile.synth ? Rows.value(tile.synth, cell.modelData.k, tile.knobsAt) : 0
                    reset: tile.presetAt[cell.modelData.k] !== undefined ? tile.presetAt[cell.modelData.k] : 0
                    fill: tile.row.colour
                    centred: cell.modelData.centred === true
                    ghost: tile.picked && tile.ghosts[cell.modelData.k] !== undefined ? tile.ghosts[cell.modelData.k] : -1
                    touched: tile.picked && tile.touched[cell.modelData.k] === true
                    tip: tile.m ? cell.modelData.text(tile.m) : ""
                    onStarted: { tile.pick(); tile.started() }
                    onFinished: tile.finished()
                    onMoved: v => tile.change(cell.modelData.k, v)
                }
                // Its number on a MIDI keyboard, on the picked tile only: the keyboard's knobs turn that one
                Rectangle {
                    visible: tile.picked
                    x: parent.width / 2 - 17 - 10; y: 0
                    width: 15; height: 15; radius: 7.5
                    color: tile.c.sel; border.color: tile.c.line
                    Text {
                        anchors.centerIn: parent
                        text: cell.index + 1
                        font.family: tile.c.font; font.pixelSize: Theme.size.small - 1; font.weight: Theme.weight.demibold
                        color: tile.c.title
                    }
                }
                Text {
                    y: kn.implicitHeight
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                    text: kn.tip                    // worked out once for both (#5376)
                    font.family: tile.c.font; font.pixelSize: Theme.size.small; color: tile.c.faint
                }
            }
        }
    }
}
