import QtQuick
import QtQuick.Layouts
import qs

// The picked track's sound, and its place in the mix. In a window too narrow for them (under ~1260 px; 1280 is its default)
// they keep their width and scroll sideways, by the wheel, a drag or the bar under them, rather than
// piling up on each other. Its Mixer page (#5322) is every track's mix instead, which scrolls by itself. Its own file
// (#5322), out of Studio.qml, which lays it out under the roll.
Flickable {
    id: bottom
    required property Item studio
    required property QtObject song
    required property QtObject recorder
    required property QtObject takes         // audio tracks' recording (AudioTakes.qml, #5318)
    readonly property QtObject c: studio.look
    readonly property Item effectsPanel: effectsPanel
    objectName: "bottomPanel"         // shell.qml's scrollPanel (pictures over IPC)
    // An instrument's families and programs (two blocks of rows) and its six knobs in one row beside the mix,
    // and the synth's five knobs in one row beside its pad and presets
    readonly property int minWidth: 1120
    readonly property bool sound: studio.panelPage === "sound"
    contentWidth: studio.mixerPage ? width : Math.max(width, minWidth)
    contentHeight: height
    clip: true
    interactive: contentWidth > width
    flickableDirection: Flickable.HorizontalFlick
    boundsBehavior: Flickable.StopAtBounds
    function scrollBy(dx) { contentX = Math.max(0, Math.min(contentWidth - width, contentX + dx)) }
    // A knob under the pointer takes the wheel first (it turns); elsewhere the wheel scrolls
    WheelHandler {
        enabled: bottom.interactive
        onWheel: e => bottom.scrollBy(-(e.angleDelta.x || e.angleDelta.y) / 2)
    }

    RowLayout {
        width: bottom.contentWidth
        height: bottom.height
        spacing: 22

        // Sound | Effects (#5299) | Mixer (#5322)
        PanelTabs {
            Layout.alignment: Qt.AlignTop
            c: studio.look
            page: studio.panelPage
            count: studio.track && studio.track.effects ? studio.track.effects.length : 0
            onPicked: p => studio.showPage(p)
        }
        MixerPanel {
            visible: studio.mixerPage
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            tracks: studio.project ? studio.project.tracks : []
            project: studio.project
            picked: bottom.song.picked
            // Read only while shown: the engine's ~30 events a second change nothing else then
            levels: visible ? studio.engine.levels : ({})
            peak: visible ? studio.engine.peak : 0
            ghosts: bottom.recorder.ghosts
            armed: bottom.takes.armed
            inputPeak: visible && studio.engine.armed === bottom.takes.armed ? studio.engine.inputPeak : 0
            onArm: i => bottom.takes.toggle(studio.project.tracks[i].id)
            onPick: i => bottom.song.pick(i)
            onEdit: (i, changes) => bottom.song.setTrack(i, changes)
            onEditSong: changes => bottom.song.setSong(changes)
            onStarted: bottom.song.beginGesture()
            onFinished: bottom.song.endGesture()
            onEffects: i => { bottom.song.pick(i); studio.showPage("effects") }
        }
        EffectsPanel {
            id: effectsPanel
            visible: studio.track !== null && studio.effectsPage
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            song: bottom.song
            track: studio.track
            ghosts: bottom.recorder.ghosts
        }
        SynthPanel {
            visible: studio.track !== null && studio.track.kind === "synth" && bottom.sound
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            synth: studio.track ? studio.track.synth : null
            ghosts: bottom.recorder.ghosts
            playing: studio.engine.playing
            onEdit: changes => bottom.song.setSynth(bottom.song.picked, changes)
            onStarted: bottom.song.beginGesture()
            onFinished: bottom.song.endGesture()
            onAudition: studio.audition(60, 100)
        }
        // The FM synth: the same panel, its own controls (#5289)
        SynthPanel {
            visible: studio.track !== null && studio.track.kind === "fm" && bottom.sound
            fm: true
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            synth: studio.track ? studio.track.fm || null : null
            ghosts: bottom.recorder.ghosts
            playing: studio.engine.playing
            onEdit: changes => bottom.song.setFm(bottom.song.picked, changes)
            onStarted: bottom.song.beginGesture()
            onFinished: bottom.song.endGesture()
            onAudition: studio.audition(60, 100)
        }
        SoundPicker {
            visible: studio.track !== null && (studio.track.kind === "drums" || studio.track.kind === "sampled") && bottom.sound
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            track: studio.track
            kits: studio.engine.kits
            programs: studio.engine.programs
            soundfont: studio.engine.soundfont
            ghosts: bottom.recorder.ghosts
            engine: studio.engine
            playing: studio.engine.playing
            onEdit: changes => bottom.song.setTrack(bottom.song.picked, changes)
            onEditSound: changes => bottom.song.setSound(bottom.song.picked, changes)
            onStarted: bottom.song.beginGesture()
            onFinished: bottom.song.endGesture()
            onAudition: studio.audition(studio.track.kind === "drums" ? 36 : 60, 100)
        }
        // An audio track's input and Arm (#5318)
        AudioPanel {
            visible: studio.track !== null && studio.track.kind === "audio" && bottom.sound
            Layout.fillWidth: true; Layout.fillHeight: true
            c: studio.look
            engine: studio.engine
            takes: bottom.takes
            track: studio.track
            onEdit: changes => bottom.song.setTrack(bottom.song.picked, changes)
        }
        Rectangle { visible: !studio.mixerPage; Layout.fillHeight: true; Layout.preferredWidth: 1; color: c.divider }
        MixStrip {
            visible: !studio.mixerPage
            Layout.fillWidth: false
            Layout.preferredWidth: implicitWidth
            // At the top, so its knobs' tops are on one line with the sound's (a layout of no filling
            // child is only its own height, and was centred)
            Layout.alignment: Qt.AlignTop
            c: studio.look
            track: studio.track
            onEdit: changes => bottom.song.setTrack(bottom.song.picked, changes)
            onStarted: bottom.song.beginGesture()
            onFinished: bottom.song.endGesture()
        }
    }
    // Where the view is along the row, and a handle to drag it by
    Rectangle {
        visible: bottom.interactive
        x: bottom.contentX + bottom.contentX / bottom.contentWidth * bottom.width
        y: bottom.height - height
        width: bottom.width * bottom.width / bottom.contentWidth
        height: 4; radius: 2
        color: barDrag.pressed ? c.dim : c.line
        MouseArea {
            id: barDrag
            anchors.fill: parent; anchors.margins: -4
            preventStealing: true
            property real from: 0
            onPressed: m => from = m.x
            onPositionChanged: m => bottom.scrollBy((m.x - from) * bottom.contentWidth / bottom.width)
        }
    }
}
