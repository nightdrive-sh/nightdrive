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
    property var touched: ({})                // the controls a touched hardware knob turns (Recorder.qml, #5424)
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
    // In a narrow window the list gives way first, then the knobs wrap into a column that scrolls (#5350); its
    // narrowest: the list's and one knob's, or the better sounds' Download button's (BottomPanel scrolls sideways under that)
    readonly property int listWidth: width >= 540 ? 180 : width >= 400 ? 150 : 120
    // Our better SoundFont is on offer (BetterSounds.qml's own test, read here as its column hides with it)
    readonly property bool offer: engine !== null && engine.ready && !engine.soundfontOwn
    readonly property int minWidth: drums ? (!soundfont || offer ? 120 + 33 + 140 : 120) : programs.length ? 120 + 33 + (offer ? 180 : 94) : 220
    SoundfontDownload { id: download; engine: picker.engine }
    Timer { id: hearSoon; interval: 60; onTriggered: picker.audition() }

    // A drum track's kits: a list as the instruments' and the presets' (PresetList.qml, #5311), and beside it what
    // the recorded kits need
    RowLayout {
        anchors.fill: parent
        spacing: 16
        visible: picker.drums

        PresetList {
            Layout.preferredWidth: picker.listWidth
            Layout.fillHeight: true
            label: "kit"
            c: picker.c
            names: picker.kits.map(k => k.name)
            current: {
                for (let i = 0; i < picker.kits.length; i++) if (picker.track && picker.track.kit === picker.kits[i].id) return i
                return -1
            }
            onPicked: i => { picker.edit({ kit: picker.kits[i].id }); hearSoon.restart() }
        }
        // Only with something beside it: with the SoundFont there and our own better one, the column is empty and
        // this line stood next to the mix's own, two lines with nothing between (#5334)
        Rectangle { visible: !picker.soundfont || kitOffer.visible; Layout.fillHeight: true; width: 1; color: picker.c.divider }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10
            // Only what the user can't see for themselves: how the grid is played is left to trying it (and the key sheet)
            Text {
                Layout.fillWidth: true
                visible: !picker.soundfont
                wrapMode: Text.Wrap
                text: "The recorded kits need a SoundFont (install.sh puts one in)."
                font.family: picker.c.font; font.pixelSize: Theme.size.body; color: picker.c.faint
            }
            BetterSounds {
                id: kitOffer
                Layout.fillWidth: true
                Layout.maximumWidth: 420
                c: picker.c
                engine: picker.engine
                job: download
            }
            Item { Layout.fillHeight: true }
        }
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
        // The family's eight instruments, and over them "‹ Piano" back to the families, which slide in in their place:
        // one list a level at a time (PresetList.qml), as narrow as a name (#5311)
        Item {
            id: drill
            visible: picker.programs.length > 0
            objectName: "instrumentList"          // shell.qml's showFamilies (pictures over IPC)
            Layout.preferredWidth: picker.listWidth
            Layout.fillHeight: true
            clip: true
            property bool families: false
            // Another track, another song, or an undo of a pick: the instrument playing, in its own family's list, not
            // the families or another family left open (a family picked breaks `family`'s binding to the program)
            readonly property string playing: picker.track && !picker.drums ? picker.track.id + ":" + picker.track.program : ""
            onPlayingChanged: {
                families = false
                if (picker.track && !picker.drums) picker.family = Math.floor(picker.track.program / 8)
            }
            PresetList {
                width: drill.width; height: drill.height
                x: drill.families ? 0 : -drill.width
                Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                label: "family"
                c: picker.c
                names: picker.families
                current: picker.family
                onPicked: i => { picker.family = i; drill.families = false }
            }
            PresetList {
                width: drill.width; height: drill.height
                x: drill.families ? drill.width : 0
                Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                label: "program"
                c: picker.c
                back: picker.families[picker.family]
                names: picker.programs.slice(picker.family * 8, picker.family * 8 + 8)
                current: picker.track !== null && Math.floor(picker.track.program / 8) === picker.family ? picker.track.program % 8 : -1
                onPicked: i => { picker.edit({ program: picker.family * 8 + i }); hearSoon.restart() }
                onWentBack: drill.families = true
            }
        }
        Rectangle { visible: picker.programs.length > 0; Layout.fillHeight: true; width: 1; color: picker.c.divider }
        // The instrument's knobs, and under them the offer of better sounds while the system's SoundFont plays; in a
        // narrow window the knobs wrap, and past the panel's height the column scrolls
        VScroll {
            id: knobBox
            visible: picker.programs.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            c: picker.c
            SoundKnobs {
                width: knobBox.contentWidth
                c: picker.c
                sound: picker.track ? picker.track.sound || null : null
                ghosts: picker.ghosts
                touched: picker.touched
                playing: picker.playing
                wheel: !knobBox.canScroll
                // As many whole knobs a row as fit, sharing the row (whole pixels, so they never round over and wrap)
                readonly property int perRow: Math.max(1, Math.min(6, Math.floor((knobBox.contentWidth + spacing) / (70 + spacing))))
                knobWidth: Math.floor(Math.min(84, (knobBox.contentWidth - spacing * (perRow - 1)) / perRow))
                onEdit: changes => picker.editSound(changes)
                onStarted: picker.started()
                onFinished: picker.finished()
                onAudition: picker.audition()
            }
            BetterSounds { width: Math.min(420, knobBox.contentWidth); c: picker.c; engine: picker.engine; job: download }
        }
    }
}
