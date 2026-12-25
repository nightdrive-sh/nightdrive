import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The recording: its time, the microphone's level, the mic it records from (left of the buttons), and Record / Pause / Resume (Space), Save (⏎)
// and New (n: save and go straight on with the next). It is the whole window while a recording is made (a low strip,
// shell.qml), and the top of the tall one otherwise. Below compactMax the buttons are glyphs alone; in the strip their
// tips stay off, as there is no room under them (the key sheet, ?, has the keys).
Item {
    id: pane
    required property QtObject c
    required property var store
    required property var mics                 // the MicPicker: names and nodes
    property bool strip: false                 // the window is the strip: no tips
    property bool canExpand: false             // while recording: the recordings shown or not (l)
    property bool expanded: false
    signal pickMic()
    signal toggleList()
    readonly property bool compact: width < 520
    readonly property string micShown: store.idle ? store.mic : store.recMic
    function short(text, n) { return text.length > n ? text.slice(0, n - 1) + "…" : text }
    implicitHeight: 88

    RowLayout {
        anchors.fill: parent
        // Tasks' indent (#3977); the strip, a small window of its own, keeps its narrow edges
        anchors.leftMargin: pane.strip ? 18 : pane.c.pad + 16; anchors.rightMargin: pane.strip ? 14 : pane.c.pad + 16
        spacing: 14

        // The state: a red dot while recording (fading as the bar's icon does), a pause sign while paused, else the app's sound wave
        Text {
            Layout.alignment: Qt.AlignVCenter
            text: Icons.g(pane.store.recording ? "circle" : pane.store.idle ? "audio-lines" : "pause")
            font.family: Icons.family; font.pixelSize: pane.store.recording ? 13 : 16
            color: pane.store.recording ? pane.c.danger : pane.c.dim
            SequentialAnimation on opacity {
                running: pane.store.recording; loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
                onRunningChanged: if (!running) parent.opacity = 1
            }
            Rectangle {      // the dot filled: the glyph is a ring
                visible: pane.store.recording
                anchors.centerIn: parent; width: 9; height: 9; radius: 4.5; color: pane.c.danger
            }
        }
        Text {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: timeMetrics.advanceWidth     // the digits don't push the meter as they change
            text: pane.store.clock(pane.store.elapsed)
            font.family: pane.c.font; font.pixelSize: Theme.size.title; font.weight: Theme.w(Font.Light)
            font.features: { "tnum": 1 }
            color: pane.store.idle ? pane.c.faint : pane.c.title
            TextMetrics { id: timeMetrics; font.family: pane.c.font; font.pixelSize: Theme.size.title; font.features: { "tnum": 1 }; text: pane.store.elapsed >= 3600 ? "0:00:00" : "00:00" }
        }

        // The meter alone sets the row's middle, so the time, the meter and Record line up; the recording's name hangs
        // under it without moving it
        Item {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            implicitHeight: meter.implicitHeight
            LevelMeter {
                id: meter
                anchors.left: parent.left
                width: Math.min(parent.width, 560)        // a wide window: not a bar from edge to edge
                anchors.verticalCenter: parent.verticalCenter
                c: pane.c
                node: pane.mics.nodeOf(pane.micShown)
                live: pane.store.recording
                // The mic is open only while it is recorded from, or while the window has the keyboard (a check of the
                // mic before recording): an idle window left open doesn't listen (#4785). Focus, as QML isn't told when a
                // window is covered or on another workspace: its visible stays true there.
                active: pane.store.recording || pane.Window.active
            }
            Text {
                anchors.left: parent.left; anchors.right: meter.right
                anchors.top: meter.bottom; anchors.topMargin: 6
                visible: !pane.store.idle && !pane.compact
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: (micButton.visible ? "" : pane.mics.nameOf(pane.micShown) + "  ·  ") + pane.store.name
                font.family: pane.c.font; font.pixelSize: Theme.size.small
                color: pane.c.faint
            }
        }

        Row {
            Layout.alignment: Qt.AlignVCenter
            spacing: 8
            // The mic, left of Record: a click picks another, but not in the middle of a piece (pause first). Its label
            // cut short rather than the button squeezed. Not in the strip, where Pause, Save and New need the room:
            // its name goes under the meter there, and m still picks another while paused.
            AppBarButton {
                id: micButton
                visible: !pane.strip
                anchors.verticalCenter: parent.verticalCenter
                large: !pane.strip      // the apps' large buttons (#3977)
                c: pane.c
                glyph: "mic"
                label: pane.compact ? "" : pane.short(pane.mics.nameOf(pane.micShown), 24)
                enabled: !pane.store.recording
                tip: pane.strip ? "" : "Microphone"
                keys: "m"
                onClicked: pane.pickMic()
            }
            AppButton {
                c: pane.c; large: !pane.strip
                glyph: pane.store.recording ? "pause" : "circle"
                label: pane.compact ? "" : pane.store.recording ? "Pause" : pane.store.idle ? "Record" : "Resume"
                strong: !pane.store.recording && pane.store.idle
                tip: pane.strip ? "" : pane.store.recording ? "Pause" : pane.store.idle ? "Start recording" : "Go on"
                keys: "Space"
                onClicked: pane.store.toggle()
            }
            AppButton {
                visible: !pane.store.idle
                c: pane.c; large: !pane.strip
                glyph: "check"
                label: pane.compact ? "" : "Save"
                strong: true
                tip: pane.strip ? "" : "Save into " + (pane.store.folder || "~/Recordings").replace(/^\/home\/[^/]+/, "~")
                keys: "⏎"
                onClicked: pane.store.save()
            }
            AppButton {
                visible: !pane.store.idle
                c: pane.c; large: !pane.strip
                glyph: "plus"
                label: pane.compact ? "" : "New"
                tip: pane.strip ? "" : "Save, and start the next one"
                keys: "n"
                onClicked: pane.store.newOne()
            }
            AppIconButton {
                visible: pane.canExpand
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: pane.strip ? 26 : 36; implicitHeight: implicitWidth; glyphSize: pane.strip ? 14 : 18; radius: height / 2
                c: pane.c
                glyph: pane.expanded ? "chevron-up" : "chevron-down"
                tip: pane.strip ? "" : pane.expanded ? "Back to the strip" : "The recordings"
                keys: "Tab"
                tipAlign: "right"
                onClicked: pane.toggleList()
            }
        }
    }
}
