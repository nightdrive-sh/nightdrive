import QtQuick
import QtQuick.Layouts
import qs

// The picked track's sound, and its place in the mix. Fitted to the window's width (#5350): the page tabs at the left
// and the track's mix (MixStrip) at the right stay whole, and the page between them gives way, narrower, its lists
// narrower and its knobs wrapping into a column that scrolls up and down (VScroll.qml). Only when even the narrowest
// page doesn't fit (a window under ~800 px) does the whole panel scroll sideways, by the wheel, a touchpad or the bar
// under it (HScroll.qml). Its Mixer page (#5322) is every track's mix instead, which scrolls by itself. Its own file
// (#5322), out of Studio.qml, which lays it out under the roll.
Item {
    id: bottom
    required property Item studio
    required property QtObject song
    required property QtObject recorder
    required property QtObject takes         // audio tracks' recording (AudioTakes.qml, #5318)
    readonly property QtObject c: studio.look
    readonly property Item effectsPanel: effectsPanel
    readonly property alias flick: flick
    objectName: "bottomPanel"         // shell.qml's scrollPanel (pictures over IPC)
    readonly property bool sound: studio.panelPage === "sound"
    // Tighter in a narrow window, so the page between keeps what room there is
    readonly property bool narrow: width < 900
    readonly property int gap: narrow ? 14 : 22
    // The page shown, for its narrowest (each page's minWidth): the panel scrolls sideways under the tabs, the page
    // at its narrowest and the mix
    readonly property Item page: [effectsPanel, synthPage, fmPage, pickerPage, audioPage].find(p => p.visible) || null
    readonly property int minWidth: tabs.width + gap + (page ? page.minWidth : 0) + (gap * 2 + 1 + strip.implicitWidth)
    function scrollBy(dx) { hbar.scrollBy(dx) }
    function scrollTo(x) { hbar.scrollTo(x) }

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: studio.mixerPage ? width : Math.max(width, bottom.minWidth)
        contentHeight: height
        clip: true
        // Moved by HScroll's wheel and bar: a drag here is the knobs' and lists'
        interactive: false

        RowLayout {
            width: flick.contentWidth
            height: flick.height
            spacing: bottom.gap

            // Sound | Effects (#5299) | Mixer (#5322)
            PanelTabs {
                id: tabs
                width: bottom.narrow ? 84 : 92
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
                id: synthPage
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
                id: fmPage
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
                id: pickerPage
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
                id: audioPage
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
                id: strip
                objectName: "mixStrip"
                narrow: bottom.narrow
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
    }
    HScroll {
        id: hbar
        c: bottom.c
        view: flick
        area: bottom
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.bottomMargin: -12          // in the panel's margin under it, clear of the lists' last rows
    }
}
