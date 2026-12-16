import QtQuick
import QtQuick.Layouts
import qs

// The instrument of a drum track (its kit) or of a recorded-instrument track (a General MIDI program from the
// SoundFont, found by its family first: Piano, Bass, Strings…, and under it the knobs that make it one's own:
// SoundKnobs.qml). A pick is heard at once.
Item {
    id: picker
    required property QtObject c
    property var track: null
    property var kits: []
    property var programs: []
    property string soundfont: ""
    property QtObject engine: null            // for the better SoundFont's offer (BetterSounds.qml)
    property bool playing: false
    property var ghosts: ({})                 // where a MIDI keyboard's uncaught knobs are (Recorder.qml), for SoundKnobs
    signal edit(var changes)
    signal editSound(var changes)
    signal started()
    signal finished()
    signal audition()

    readonly property bool drums: track !== null && track.kind === "drums"
    readonly property var families: ["Piano", "Chromatic", "Organ", "Guitar", "Bass", "Strings", "Ensemble", "Brass",
        "Reed", "Pipe", "Synth Lead", "Synth Pad", "Synth FX", "Ethnic", "Percussive", "Effects"]
    property int family: track && !drums ? Math.floor(track.program / 8) : 0
    SoundfontDownload { id: download; engine: picker.engine }
    Timer { id: hearSoon; interval: 60; onTriggered: picker.audition() }

    ColumnLayout {
        anchors.fill: parent
        spacing: 10
        visible: picker.drums

        Text {
            text: "Kit"
            font.family: picker.c.font; font.pixelSize: Theme.size.body; color: picker.c.text
        }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: picker.kits
                delegate: Chip {
                    required property var modelData
                    c: picker.c
                    text: modelData.name
                    on: picker.track !== null && picker.track.kit === modelData.id
                    onClicked: { picker.edit({ kit: modelData.id }); hearSoon.restart() }
                }
            }
        }
        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: "Click a cell for a hit, drag along a row to paint hits on every step. Right button or a double click takes one away."
                + (picker.soundfont ? "" : "  The recorded kits need a SoundFont (install.sh puts one in).")
            font.family: picker.c.font; font.pixelSize: Theme.size.small; color: picker.c.faint
        }
        BetterSounds {
            Layout.fillWidth: true
            Layout.maximumWidth: 420
            c: picker.c
            engine: picker.engine
            job: download
        }
        Item { Layout.fillHeight: true }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 16
        visible: !picker.drums

        ColumnLayout {
            visible: picker.programs.length === 0
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 10
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "No SoundFont found, so this track plays on the synth. Download one below, or run Studio's installer (or install fluid-soundfont-gm), for recorded instruments: piano, bass, strings, brass and more."
                font.family: picker.c.font; font.pixelSize: Theme.size.body; color: picker.c.dim
            }
            BetterSounds { Layout.fillWidth: true; c: picker.c; engine: picker.engine; job: download }
        }
        // The families, and under them the offer of better sounds while the system's SoundFont plays
        ColumnLayout {
            visible: picker.programs.length > 0
            Layout.preferredWidth: 250
            Layout.maximumWidth: 250
            Layout.fillHeight: true
            spacing: 10
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Repeater {
                    model: picker.families
                    delegate: Chip {
                        required property var modelData
                        required property int index
                        c: picker.c
                        text: modelData
                        on: picker.family === index
                        onClicked: picker.family = index
                    }
                }
            }
            BetterSounds { Layout.fillWidth: true; c: picker.c; engine: picker.engine; job: download }
            Item { Layout.fillHeight: true }
        }
        Rectangle { visible: picker.programs.length > 0; Layout.fillHeight: true; width: 1; color: picker.c.divider }
        // The family's eight instruments, and the knobs under them
        ColumnLayout {
            id: right
            visible: picker.programs.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 4
            GridLayout {
                Layout.fillWidth: true
                // Four to a row when they fit (two rows, room for the knobs), else two
                columns: right.width >= 480 ? 4 : 2
                columnSpacing: 6
                rowSpacing: 5
                Repeater {
                    model: 8
                    delegate: Chip {
                        required property int index
                        readonly property int program: picker.family * 8 + index
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1      // equal columns, whatever their names' lengths
                        c: picker.c
                        text: picker.programs[program] || ""
                        on: picker.track !== null && picker.track.program === program
                        onClicked: { picker.edit({ program: program }); hearSoon.restart() }
                    }
                }
            }
            SoundKnobs {
                Layout.fillWidth: true
                c: picker.c
                sound: picker.track ? picker.track.sound || null : null
                ghosts: picker.ghosts
                playing: picker.playing
                // Whole pixels, so six of them never round over the row and wrap
                knobWidth: Math.floor(Math.max(70, Math.min(84, (right.width - spacing * 5) / 6)))
                onEdit: changes => picker.editSound(changes)
                onStarted: picker.started()
                onFinished: picker.finished()
                onAudition: picker.audition()
            }
            Item { Layout.fillHeight: true }
        }
    }
}
