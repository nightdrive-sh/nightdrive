import QtQuick
import qs
import "mix.js" as Mix

// The picked track's volume and pan in the bottom panel's tabs' line (#5365): two slim sliders, the volume's groove
// showing the track's level as it plays, so how loud it is set and how loud it sounds read together. Its Mute and Solo
// are on the Mixer page and in the track list (m, s). Drag or scroll either; a double click puts it back to its default. The same
// values and ranges as the Mixer's knobs (mix.js). A Launchkey's Capture MIDI + knob 1 or 2 turns them (#5368): until the
// knob reaches the value, a ring on the groove shows where it is, as on a knob (Recorder.qml's ghosts); a Komplete
// Kontrol A's knob touched with Shift rings the handle it turns (#5424).
Row {
    id: lv
    required property QtObject c
    property var track: null
    property real peak: 0                   // the track's peak now (the engine's levels), 0 when silent
    property bool narrow: false             // a narrow window: shorter grooves, no values
    property var touched: ({})              // the controls a touched hardware knob turns, by the same keys (#5424)
    property var ghosts: ({})               // where uncaught MIDI knobs are, by "mix:<control>:<id>" (Recorder.qml)
    signal edit(var changes)
    signal started()
    signal finished()
    objectName: "trackLevel"
    spacing: 10
    height: 34

    readonly property var vol: Mix.LIST[0]
    readonly property var pan: Mix.LIST[1]
    function raw(d) { return track ? track[d.k] : d.reset }
    function pos(d) { return (raw(d) - d.min) / (d.max - d.min) }
    function set(d, v) {
        const o = {}
        o[d.k] = d.min + Math.max(0, Math.min(1, v)) * (d.max - d.min)
        edit(o)
    }

    component Groove: Item {
        id: g
        property var d
        property real meter: -1             // 0–1 drawn in the groove, -1 none
        readonly property real value: lv.pos(d)
        readonly property string ghostKey: "mix:" + d.k + ":" + (lv.track ? lv.track.id : 0)
        readonly property real ghost: lv.ghosts[ghostKey] !== undefined ? lv.ghosts[ghostKey] : -1
        readonly property bool touched: lv.touched[ghostKey] === true
        objectName: "level:" + d.label
        anchors.verticalCenter: parent.verticalCenter
        height: 20
        Rectangle {
            id: groove
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 6; radius: 3
            color: Qt.rgba(1, 1, 1, 0.08)
            // Pan fills from the middle towards its side, volume from the left
            Rectangle {
                readonly property real from: g.d.centred ? Math.min(0.5, g.value) : 0
                readonly property real to: g.d.centred ? Math.max(0.5, g.value) : g.value
                x: parent.width * from; width: Math.max(g.d.centred ? 0 : height, parent.width * (to - from))
                height: parent.height; radius: height / 2
                color: lv.c.primary; opacity: area.pressed ? 1 : 0.8
            }
            Rectangle {
                visible: g.meter > 0
                y: 2; width: parent.width * Math.max(0, g.meter); height: 2; radius: 1
                color: g.meter > 1 - 6 / Mix.FLOOR_DB ? lv.c.warning : lv.c.ok; opacity: 0.9
            }
        }
        // A Komplete Kontrol A's knob touched with Shift held (#5424): a ring in the theme's colour round the handle
        Rectangle {
            objectName: "touchRing"
            x: groove.width * g.value - width / 2; anchors.verticalCenter: parent.verticalCenter
            width: 20; height: 20; radius: 10
            color: "transparent"
            border.color: lv.c.primary; border.width: 1.5
            opacity: g.touched ? 0.8 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 120 } }
        }
        Rectangle {
            x: groove.width * g.value - width / 2; anchors.verticalCenter: parent.verticalCenter
            width: 12; height: 12; radius: 6
            color: lv.c.title
        }
        // The keyboard's knob, not caught yet: a ring where it is, so it shows which way to turn it
        Rectangle {
            objectName: "ghost"
            visible: g.ghost >= 0
            x: groove.width * g.ghost - width / 2; anchors.verticalCenter: parent.verticalCenter
            width: 12; height: 12; radius: 6
            color: "transparent"
            // Bolder than a knob's: it may sit on the groove's fill
            border.color: lv.c.title; border.width: 2
            opacity: 0.85
        }
        MouseArea {
            id: area
            anchors.fill: parent; anchors.leftMargin: -6; anchors.rightMargin: -6
            cursorShape: Qt.PointingHandCursor
            preventStealing: true
            function at(x) { return (x - 6) / groove.width }
            onPressed: m => { lv.started(); lv.set(g.d, at(m.x)) }
            onPositionChanged: m => { if (pressed) lv.set(g.d, at(m.x)) }
            onReleased: lv.finished()
            onCanceled: lv.finished()
            onDoubleClicked: { lv.started(); lv.set(g.d, (g.d.reset - g.d.min) / (g.d.max - g.d.min)); lv.finished() }
            onWheel: w => {
                const d = w.angleDelta.y || w.angleDelta.x
                if (!d) return
                lv.started(); lv.set(g.d, g.value + (d > 0 ? 0.03 : -0.03)); lv.finished()
            }
        }
    }
    component Label: Text {
        anchors.verticalCenter: parent.verticalCenter
        font.family: lv.c.font; font.pixelSize: Theme.size.body; color: lv.c.text
    }
    component Value: Text {
        anchors.verticalCenter: parent.verticalCenter
        visible: !lv.narrow
        font.family: lv.c.font; font.pixelSize: Theme.size.small; color: lv.c.faint
    }

    Label { text: "Volume" }
    Groove { width: lv.narrow ? 90 : 150; d: lv.vol; meter: Mix.meter(lv.peak) }
    Value { width: 26; text: Mix.shown("volume", lv.raw(lv.vol)) }
    Label { text: "Pan" }
    Groove { width: lv.narrow ? 54 : 70; d: lv.pan }
    Value { width: 30; text: Mix.shown("pan", lv.raw(lv.pan)) }
}
