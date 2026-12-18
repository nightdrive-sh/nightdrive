import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "pieces.js" as Pieces

// One piece of a drum track's kit on the Mixer page (#5431): a narrow column beside the track's, its name and its
// Volume (dB) and Pan, one over the other (pieces.js). A click on its name or an empty spot picks it (and its track),
// so a MIDI keyboard's knobs 1 and 2 turn it; its knobs leave the pick as it is, as a track's column's do (#5430).
// No meter, Mute or Solo: the engine measures a track's sound, not a piece's.
Rectangle {
    id: col
    required property QtObject c
    property var track: null
    property int key: 0
    property string name: ""
    property bool picked: false
    property var ghosts: ({})               // where uncaught MIDI knobs are, by "piece:<control>:<track id>:<key>"
    property var touched: ({})              // the controls a touched hardware knob turns, by the same keys (#5424)
    signal pick()
    signal edit(var changes)
    signal started()
    signal finished()
    readonly property var value: Pieces.get(track, key)
    readonly property bool turned: value.gain !== 0 || value.pan !== 0
    objectName: "piece:" + name
    implicitWidth: 78
    radius: 8
    color: picked ? c.sel : hover.hovered ? c.hover : "transparent"

    HoverHandler { id: hover }
    TapHandler { onTapped: point => { if (!col.onControl(point.position)) col.pick() } }
    // Whether (x, y) is on a knob: the item under it, down through the layout, has a knob's signal
    function onControl(p) {
        let it = col, x = p.x, y = p.y
        while (it) {
            if (it !== col && it.moved !== undefined) return true
            const next = it.childAt(x, y)
            if (!next) return false
            const q = it.mapToItem(next, x, y)
            it = next; x = q.x; y = q.y
        }
        return false
    }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 6; anchors.topMargin: 8
        spacing: 0
        Text {
            Layout.fillWidth: true
            Layout.preferredHeight: 20
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
            text: col.name
            elide: Text.ElideRight
            font.family: col.c.font; font.pixelSize: Theme.size.small
            // A piece turned from where the kit has it reads brighter, so a changed kit shows at a glance
            font.weight: col.turned ? Theme.weight.demibold : Theme.weight.normal
            color: col.turned || col.picked ? col.c.title : col.c.text
        }
        Repeater {
            model: Pieces.LIST
            delegate: Knob {
                required property var modelData
                readonly property real span: modelData.max - modelData.min
                readonly property real raw: col.value[modelData.k]
                readonly property string ghostKey: "piece:" + modelData.k + ":" + (col.track ? col.track.id : 0) + ":" + col.key
                Layout.alignment: Qt.AlignHCenter
                c: col.c
                size: 30; topPad: 6
                fill: col.c.dim
                centred: modelData.centred === true
                label: modelData.label
                reset: (modelData.reset - modelData.min) / span
                value: (raw - modelData.min) / span
                valueText: Pieces.shown(modelData.k, raw)
                tip: modelData.k === "gain" ? Pieces.shown("gain", raw) + " dB" : ""
                ghost: col.ghosts[ghostKey] !== undefined ? col.ghosts[ghostKey] : -1
                touched: col.touched[ghostKey] === true
                onStarted: col.started()
                onFinished: col.finished()
                onMoved: v => {
                    const o = {}
                    o[modelData.k] = modelData.min + v * span
                    col.edit(o)
                }
            }
        }
        Item { Layout.fillHeight: true }
    }
}
