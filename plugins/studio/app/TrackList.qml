import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "TrackColors.js" as TrackColors

// The sidebar: the song's tracks (a double click renames one), buttons to add a synth, an FM synth, a drum, a
// recorded-instrument or an audio track (#5318), and the MIDI keyboards found. An armed audio track shows a red mic.
// A track hidden from the faint background (h) shows a crossed-out eye; a click on it shows it again.
AppSidebar {
    id: side
    property var tracks: []
    property int picked: 0
    property var midiPorts: []
    property bool recording: false
    property int armed: -1                      // the armed audio track's id
    signal pick(int i)
    signal rename(int i, string name)
    signal add(string kind)
    signal menu(Item row, point pos, int i)     // a right click: the track's menu (TrackMenu.qml) at the pointer
    signal unhide(int i)                        // a click on a hidden track's eye: behind the others again (#5348)
    title: "Studio"
    // The kit's sidebar title as Mail's and Notes' have it: their size, its top where theirs is
    titleSize: 19
    titleY: c.logoTop
    spacing: 2

    readonly property var glyphs: ({ synth: "audio-waveform", drums: "drum", sampled: "piano", fm: "bell-electric", audio: "mic-vocal" })
    property int editing: -1

    // The menu of track i as a right click on its row opens it (IPC trackMenu, for checks and screenshots)
    function openMenu(i) {
        const row = rowsRep.itemAt(i)
        if (row) menu(row, Qt.point(row.width / 2, row.height / 2), i)
    }

    // The rows by count, each reading its track: a new list each edit (Song.qml makes one) would otherwise build every
    // row again, most of a knob step's time in the window (#5317)
    Repeater {
        id: rowsRep
        model: side.tracks.length
        delegate: AppNavRow {
            id: row
            required property int index
            objectName: "trackRow" + index
            readonly property var modelData: side.tracks[index] || ({})
            c: side.c
            glyph: side.glyphs[modelData.kind] || "music"
            label: side.editing === index ? "" : modelData.name
            selected: side.picked === index
            glyphColor: TrackColors.of(side.c.primary, modelData.id)   // the colour of its notes in the roll
            readonly property bool armed: modelData.id === side.armed
            countGlyph: armed ? "mic" : modelData.mute ? "volume-x" : modelData.solo ? "headphones" : ""
            countColor: armed ? side.c.danger : modelData.solo ? side.c.accent : side.c.faint
            // Hidden from the faint notes behind the other tracks (h): a crossed-out eye at the right, left of it
            // the mute, solo or armed mark
            countInset: modelData.hidden ? 23 : 0
            onClicked: side.pick(index)
            TapHandler { onDoubleTapped: side.editing = row.index }
            AppRightTap {
                // Only the menu: the picked track, its roll and the panel's page stay as they were (#5422)
                onTapped: ev => side.menu(row, ev.position, row.index)
            }
            Text {
                objectName: "hiddenEye" + row.index
                visible: !!row.modelData.hidden
                anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("eye-off")
                font.family: Icons.familyLight; font.pixelSize: 15
                color: eyeMouse.containsMouse ? side.c.text : side.c.faint
                MouseArea {
                    id: eyeMouse
                    objectName: "hiddenEyeMouse"
                    anchors.fill: parent; anchors.margins: -5
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: side.unhide(row.index)
                }
            }
            TextInput {
                visible: side.editing === row.index
                clip: true      // a long name scrolls inside the row, not out past its edges (#5899)
                anchors.left: parent.left; anchors.leftMargin: 41
                anchors.right: parent.right; anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.name
                font.family: side.c.font; font.pixelSize: 13
                color: side.c.title
                selectionColor: side.c.textSel; selectedTextColor: side.c.textSelText
                onVisibleChanged: if (visible) { forceActiveFocus(); selectAll() }
                // ⏎ taken here, not through onAccepted: it went on to the window's keys too, which play from the start
                Keys.onPressed: e => {
                    if (e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter) return
                    e.accepted = true
                    side.rename(row.index, text.trim() || row.modelData.name)
                    side.editing = -1
                }
                Keys.onEscapePressed: side.editing = -1
                onActiveFocusChanged: if (!activeFocus && side.editing === row.index) side.editing = -1
            }
        }
    }

    Item { Layout.preferredHeight: 10 }
    Text {
        Layout.leftMargin: 26
        text: "Add a track"
        font.family: side.c.font; font.pixelSize: Theme.size.body; color: side.c.faint
    }
    Flow {
        Layout.leftMargin: 22; Layout.rightMargin: 12; Layout.topMargin: 4
        Layout.fillWidth: true
        spacing: 5
        Chip { c: side.c; text: "Synth"; onClicked: side.add("synth") }
        Chip { c: side.c; text: "FM"; onClicked: side.add("fm") }
        Chip { c: side.c; text: "Drums"; onClicked: side.add("drums") }
        Chip { c: side.c; text: "Instrument"; onClicked: side.add("sampled") }
        Chip { c: side.c; text: "Audio"; onClicked: side.add("audio") }
    }

    Item { Layout.fillHeight: true }

    // The keyboards Studio hears, and whether it is recording them
    RowLayout {
        Layout.leftMargin: 26; Layout.rightMargin: 12
        spacing: 8
        Text {
            text: Icons.g(side.recording ? "circle" : "keyboard-music")
            font.family: Icons.family; font.pixelSize: 13
            color: side.recording ? side.c.danger : side.midiPorts.length ? side.c.accent : side.c.faint
        }
        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: side.midiPorts.length ? side.midiPorts.join(", ") : "No MIDI keyboard"
            font.family: side.c.font; font.pixelSize: Theme.size.body
            color: side.midiPorts.length ? side.c.dim : side.c.faint
        }
    }
}
