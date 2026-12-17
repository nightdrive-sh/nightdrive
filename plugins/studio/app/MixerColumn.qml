import QtQuick
import QtQuick.Layouts
import qs
import "mix.js" as Mix
import "TrackColors.js" as TrackColors

// One track on the Mixer page (#5322, Jari's pick B of four mockups): its name in its colour, its meter, Volume, Pan,
// Reverb and Delay two by two (the track panel's knobs, mix.js) and Mute and Solo; its effects' count opens its Effects
// page. A click on the column picks the track. `master` is the song's own column: its meter and the shared reverb and
// delay every track sends to (MasterFx.qml, #5339), as the song has no volume of its own.
Rectangle {
    id: col
    required property QtObject c
    property var track: null
    property bool picked: false
    property bool master: false
    property real peak: 0
    property var ghosts: ({})               // where uncaught MIDI knobs are, by "mix:<control>:<id>" (Recorder.qml)
    property var project: null              // the master's: the song, for its reverb and delay
    // An audio track's (#5318): Arm beside Mute and Solo, and its input's meter under its own while armed
    readonly property bool audio: !master && track !== null && track.kind === "audio"
    property bool armed: false
    property real inputPeak: 0
    signal arm()
    signal pick()
    signal edit(var changes)                // a track's mix, or the master's song changes (reverb, delay)
    signal started()
    signal finished()
    signal effects()
    readonly property color tint: master ? c.title : TrackColors.of(c.primary, track ? track.id : 1)
    readonly property bool muted: !master && track !== null && track.mute
    readonly property int fxCount: track && track.effects ? track.effects.filter(f => f.on !== false).length : 0
    objectName: master ? "mixer:master" : "mixer:" + (track ? track.name : "")
    // The master's fits its effects; an audio track's is wider: three chips under its knobs (Arm too)
    implicitWidth: master ? masterFx.implicitWidth + 16 : audio ? 172 : 150
    radius: 10
    // The theme's selection colour, as the kit's picked rows and sidebar have it (#5340), not a grey of its own
    color: picked ? c.sel : hover.hovered ? c.hover : "transparent"

    HoverHandler { id: hover }
    TapHandler { enabled: !col.master; onTapped: col.pick() }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 8
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            spacing: 7
            Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: col.tint; opacity: col.muted ? 0.35 : 1 }
            Text {
                Layout.fillWidth: true
                text: col.master ? "Master" : col.track ? col.track.name : ""
                elide: Text.ElideRight
                font.family: col.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: col.muted ? col.c.faint : col.c.title
            }
            Text {
                visible: !col.master && col.fxCount > 0
                text: col.fxCount + " fx"
                font.family: col.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                color: fxHover.hovered ? col.c.title : col.c.accent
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
            columns: 2; columnSpacing: -6; rowSpacing: 2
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
        MasterFx {
            id: masterFx
            visible: col.master
            Layout.fillWidth: true; Layout.topMargin: 2
            c: col.c
            project: col.project
            onEdit: changes => col.edit(changes)
            onStarted: col.started()
            onFinished: col.finished()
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
