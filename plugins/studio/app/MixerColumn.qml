import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "mix.js" as Mix
import "effects.js" as Effects
import "TrackColors.js" as TrackColors

// One track on the Mixer page (#5322, Jari's pick B of four mockups): its name in its colour, its meter, Volume and Pan
// (the track panel's knobs, mix.js) and Mute and Solo; its effects' count opens its Effects page. A click on the column's
// name or an empty spot picks the track; its controls leave the pick as it is (#5430). A drum track's ▸ opens its kit's
// pieces beside it (#5431, PieceColumn.qml). `master` is the song's own
// column: its meter and its effects over the whole mix (#5382), listed by name, which open
// the Master's page (the Effects page for them), as the song has no volume of its own.
Rectangle {
    id: col
    required property QtObject c
    property var track: null
    property bool picked: false
    property bool master: false
    property real peak: 0
    property var touched: ({})              // the controls a touched hardware knob turns, by the same keys (#5424)
    property var ghosts: ({})               // where uncaught MIDI knobs are, by "mix:<control>:<id>" (Recorder.qml)
    property var project: null              // the master's: the song, for its effects
    // An audio track's (#5318): Arm beside Mute and Solo, and its input's meter under its own while armed
    readonly property bool audio: !master && track !== null && track.kind === "audio"
    property bool armed: false
    property real inputPeak: 0
    signal arm()
    signal pick()
    signal edit(var changes)                // a track's mix
    signal started()
    signal finished()
    signal effects()
    // A drum track's kit pieces beside it (#5431, PieceColumn.qml): shown or not, the song's `piecesOpen`
    readonly property bool drums: !master && track !== null && track.kind === "drums"
    property bool open: false
    signal togglePieces()
    readonly property color tint: master ? c.title : TrackColors.of(c.primary, track ? track.id : 1)
    readonly property bool muted: !master && track !== null && track.mute
    readonly property var fxList: master ? (project && project.effects ? project.effects : []) : track && track.effects ? track.effects : []
    readonly property int fxCount: fxList.filter(f => f.on !== false).length
    objectName: master ? "mixer:master" : "mixer:" + (track ? track.name : "")
    // An audio track's is wider: three chips under its knobs (Arm too)
    implicitWidth: audio ? 172 : 150
    radius: 10
    // The theme's selection colour, as the kit's picked rows and sidebar have it (#5340), not a grey of its own
    color: picked ? c.sel : hover.hovered ? c.hover : "transparent"

    HoverHandler { id: hover }
    // A tap on its name or an empty spot picks the track; one on a knob, Mute, Solo, Arm or the effects' badge only
    // does that (#5430): the chips' own TapHandler leaves the tap to this one too, which picked a track just muted
    TapHandler { enabled: !col.master; onTapped: point => { if (!col.onControl(point.position)) col.pick() } }
    // Whether (x, y) in the column is on a control: the item under it, down through the layouts, is a Knob, a Chip or
    // the badge (each has its own signal)
    function onControl(p) {
        let it = col, x = p.x, y = p.y
        while (it) {
            if (it !== col && (it.moved !== undefined || it.clicked !== undefined || it === fxBadge)) return true
            const next = it.childAt(x, y)
            if (!next) return false
            const q = it.mapToItem(next, x, y)
            it = next; x = q.x; y = q.y
        }
        return false
    }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 8
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            // As high with the badge as without, so every column's name and knobs stay level
            Layout.preferredHeight: Math.max(fxBadge.implicitHeight, 20)
            spacing: 7
            Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: col.tint; opacity: col.muted ? 0.35 : 1 }
            Text {
                Layout.fillWidth: true
                text: col.master ? "Master" : col.track ? col.track.name : ""
                elide: Text.ElideRight
                font.family: col.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: col.muted ? col.c.faint : col.c.title
            }
            // Its effects' count in a badge, as the Effects tab has it (#5425): filled on the picked column
            // The kit's pieces beside the column, or folded away again
            AppIconButton {
                id: piecesButton
                objectName: "piecesButton"
                visible: col.drums
                Layout.preferredWidth: 20; Layout.preferredHeight: 20
                c: col.c
                glyph: col.open ? "chevron-left" : "chevron-right"
                glyphColor: col.open ? col.c.text : col.c.dim
                tip: col.open ? "Hide the kit's pieces" : "The kit's pieces: Volume and Pan of each"
                onClicked: col.togglePieces()
            }
            AppBadge {
                id: fxBadge
                c: col.c
                text: col.fxCount > 0 ? col.fxCount + " fx" : ""
                strong: col.picked || fxHover.hovered
                HoverHandler { id: fxHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: col.effects() }
            }
        }
        Item {
            // Room under it before the knobs (#5340): close above them it read as their top edge
            Layout.fillWidth: true; Layout.preferredHeight: 5; Layout.topMargin: 2; Layout.bottomMargin: 8
            MixMeter { anchors.fill: parent; c: col.c; peak: col.peak }
            // The input's level, a thinner line just under the track's own, in the gap before the knobs: an armed
            // column's knobs stay on one line with the others'
            MixMeter {
                objectName: "inputMeter"
                visible: col.armed
                anchors.top: parent.bottom; anchors.topMargin: 2
                width: parent.width; height: 2
                c: col.c
                peak: col.inputPeak
            }
        }
        Grid {
            visible: !col.master
            Layout.alignment: Qt.AlignHCenter
            columns: 2; columnSpacing: -6
            Repeater {
                model: Mix.LIST
                delegate: Knob {
                    required property var modelData
                    readonly property real span: modelData.max - modelData.min
                    readonly property real raw: col.track ? col.track[modelData.k] : modelData.reset
                    readonly property string ghostKey: "mix:" + modelData.k + ":" + (col.track ? col.track.id : 0)
                    c: col.c
                    size: 34; topPad: 4
                    fill: col.c.dim
                    centred: modelData.centred === true
                    label: modelData.label
                    reset: (modelData.reset - modelData.min) / span
                    value: (raw - modelData.min) / span
                    valueText: Mix.shown(modelData.k, raw)
                    // Knob n turns track n's Volume here; with Capture MIDI held, knobs 1–4 the picked track's four (#5368)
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
        }
        // The master's effects by name, in the order the mix goes through them (an Off one faint), and the button to
        // its page, where they are added and turned: a column has no room for an effect's knobs
        Repeater {
            model: col.master ? col.fxList : []
            delegate: Text {
                required property var modelData
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: { const d = Effects.byType(modelData.type); return d ? d.name : modelData.type }
                font.family: col.c.font; font.pixelSize: Theme.size.body
                color: modelData.on === false ? col.c.faint : col.c.text
            }
        }
        Chip {
            objectName: "masterEffects"
            visible: col.master
            Layout.alignment: Qt.AlignHCenter; Layout.topMargin: col.fxList.length ? 6 : 0
            c: col.c
            text: col.fxList.length ? "Effects" : "+ Effect"
            width: 96
            onClicked: col.effects()
        }
        Row {
            visible: !col.master
            Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 6
            spacing: 6
            // Three to a column on an audio track: narrower, so they still fit its width
            readonly property int chipW: col.audio ? 46 : 56
            Chip { c: col.c; tinted: col.picked; text: "Mute"; width: parent.chipW; on: col.muted; onClicked: col.edit({ mute: !col.track.mute }) }
            Chip { c: col.c; tinted: col.picked; text: "Solo"; width: parent.chipW; on: col.track ? col.track.solo : false; onClicked: col.edit({ solo: !col.track.solo }) }
            Chip { visible: col.audio; c: col.c; tinted: col.picked; text: "Arm"; width: parent.chipW; on: col.armed; onClicked: col.arm() }
        }
        Item { Layout.fillHeight: true }
    }
}
