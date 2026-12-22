import QtQuick
import QtQuick.Layouts
import qs
import "TrackColors.js" as TrackColors
import "notefx.js" as NoteFx

// The picked track's sound, its effects and every track's mix, under the roll and the track list: the window's whole
// width (#5365). Its pages are tabs over it (PanelTabs.qml), beside the picked track's name, and at the right of that
// line the track's volume and pan (TrackLevel.qml), on the Master's page too (#5427); the rest of the track's mix is on the Mixer page. Fitted to the
// window's width (#5350): the page gives way, its lists narrower and its knobs wrapping into a column that scrolls up
// and down (VScroll.qml), and only when even the narrowest page doesn't fit does it scroll sideways, by the wheel, a
// touchpad or the bar under it (HScroll.qml). The Mixer page scrolls by itself. Its own file (#5322), out of
// Studio.qml, which lays it out under the roll.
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
    // The page shown, for its narrowest (each page's minWidth): the panel scrolls sideways under the tabs' line once
    // the page is at its narrowest
    readonly property Item page: [effectsPanel, synthPage, fmPage, pickerPage, audioPage].find(p => p.visible) || null
    readonly property int minWidth: page ? page.minWidth : 0
    function scrollBy(dx) { hbar.scrollBy(dx) }
    function scrollTo(x) { hbar.scrollTo(x) }

    // The tabs' line: the track, its pages, and its volume and pan at the right
    Item {
        id: head
        width: parent.width; height: 34
        Row {
            spacing: 26
            height: parent.height
            Row {
                visible: !bottom.narrow && studio.track !== null && !studio.masterPage
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 10; height: 10; radius: 5
                    color: studio.track ? TrackColors.of(bottom.c.primary, studio.track.id) : "transparent"
                }
                Text {
                    width: Math.min(implicitWidth, 160); elide: Text.ElideRight
                    text: studio.track ? studio.track.name : ""
                    font.family: bottom.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
                    color: bottom.c.title
                }
            }
            PanelTabs {
                id: tabs
                c: bottom.c
                page: studio.panelPage
                count: studio.track && studio.track.effects ? studio.track.effects.length : 0
                onPicked: p => studio.showPage(p)
            }
            // The open note-effect group's tab (#5367): its chain is the Effects page's while it shows
            NoteFxTab {
                c: bottom.c
                group: studio.noteGroup
                count: studio.noteGroup ? NoteFx.notesOf(studio.track.notes, studio.noteGroup.id).length : 0
                tint: studio.noteGroup ? TrackColors.ofNoteFx(TrackColors.of(bottom.c.primary, studio.track.id), studio.noteGroup.id) : bottom.c.primary
                onClosed: studio.showPage("effects")
                onRemoved: bottom.song.removeNoteFx(bottom.song.picked, studio.noteGroup.id)
            }
            // The master's effects (#5382), the Effects page's while it shows
            MasterTab {
                c: bottom.c
                shown: studio.masterPage
                narrow: bottom.narrow
                onClosed: studio.showPage("mixer")
            }
        }
        // On the Master's page too (#5427): a keyboard's mix button + knob 1–2 turns the picked track's Volume and Pan on
        // any page, and the Master's page has no column of it, so its ring and marker would show nowhere. The Master's
        // tab hides the track's name at the left, so it stands here beside them, to say whose they are.
        Row {
            anchors.right: parent.right
            height: parent.height
            spacing: 10
            visible: !studio.mixerPage && studio.track !== null
            Row {
                objectName: "masterTrackName"
                visible: studio.masterPage && !bottom.narrow
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 10; height: 10; radius: 5
                    color: studio.track ? TrackColors.of(bottom.c.primary, studio.track.id) : "transparent"
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, 120); elide: Text.ElideRight
                    text: studio.track ? studio.track.name : ""
                    font.family: bottom.c.font; font.pixelSize: Theme.size.body
                    color: bottom.c.text
                }
            }
            TrackLevel {
                visible: !studio.mixerPage && studio.track !== null
                c: bottom.c
                narrow: bottom.narrow
                track: studio.track
                ghosts: bottom.recorder.ghosts
                touched: bottom.recorder.touched
                peak: visible && studio.track ? studio.engine.levels[studio.track.id] || 0 : 0
                onEdit: changes => bottom.song.setTrack(bottom.song.picked, changes)
                onStarted: bottom.song.beginGesture()
                onFinished: bottom.song.endGesture()
            }
        }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.topMargin: head.height + 10
        contentWidth: studio.mixerPage ? width : Math.max(width, bottom.minWidth)
        contentHeight: height
        clip: true
        // Moved by HScroll's wheel and bar: a drag here is the knobs' and lists'
        interactive: false

        RowLayout {
            width: flick.contentWidth
            height: flick.height
            spacing: bottom.gap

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
                touched: bottom.recorder.touched
                armed: bottom.takes.armed
                inputPeak: visible && studio.engine.armed === bottom.takes.armed ? studio.engine.inputPeak : 0
                onArm: i => bottom.takes.toggle(studio.project.tracks[i].id)
                piece: bottom.song.piece
                rows: studio.engine.drumRows
                // The track's own column picks it rather than a piece of it (#5431)
                onPick: i => { bottom.song.pick(i); bottom.song.piece = -1 }
                onEdit: (i, changes) => bottom.song.setTrack(i, changes)
                onPickPiece: (i, key) => bottom.song.pickPiece(i, key)
                onEditPiece: (i, key, changes) => bottom.song.setPiece(i, key, changes)
                onTogglePieces: i => bottom.song.setPiecesOpen(i, !studio.project.tracks[i].piecesOpen)
                onMasterEffects: studio.showPage("master")
                onStarted: bottom.song.beginGesture()
                onFinished: bottom.song.endGesture()
                onEffects: i => { bottom.song.pick(i); studio.showPage("effects") }
            }
            EffectsPanel {
                id: effectsPanel
                visible: studio.masterPage ? studio.project !== null : studio.track !== null && (studio.effectsPage || studio.noteGroup !== null)
                Layout.fillWidth: true; Layout.fillHeight: true
                c: studio.look
                song: bottom.song
                // A note group's chain (#5367) under an id of its own, so another group starts at its first effect
                notes: studio.noteGroup !== null
                // The master's chain (#5382): the song's own effects, edited as Song's track `master`
                master: studio.masterPage
                track: master ? { id: -1, effects: studio.project ? studio.project.effects || [] : [] }
                       : notes ? { id: -(studio.track.id * 1000 + studio.noteGroup.id), effects: studio.noteGroup.effects } : studio.track
                ghosts: notes ? ({}) : bottom.recorder.ghosts
                touched: notes ? ({}) : bottom.recorder.touched
            }
            // The synth: its rows (#5364), the picked one's knobs the keyboard's
            SynthRows {
                id: synthPage
                visible: studio.track !== null && studio.track.kind === "synth" && bottom.sound
                Layout.fillWidth: true; Layout.fillHeight: true
                c: studio.look
                synth: studio.track ? studio.track.synth : null
                sound: (studio.track ? studio.track.id : "") + ":" + bottom.song.era      // era: an undo, or a song opened
                ghosts: bottom.recorder.ghosts
                touched: bottom.recorder.touched
                playing: studio.engine.playing
                row: bottom.recorder.synthRow
                onPickRow: i => bottom.recorder.synthRow = i
                onEdit: changes => bottom.song.setSynth(bottom.song.picked, changes)
                onStarted: bottom.song.beginGesture()
                onFinished: bottom.song.endGesture()
                onAudition: studio.hearChange(60)
            }
            // The FM synth: its pad, presets and knobs (#5289)
            FmPanel {
                id: fmPage
                visible: studio.track !== null && studio.track.kind === "fm" && bottom.sound
                Layout.fillWidth: true; Layout.fillHeight: true
                c: studio.look
                synth: studio.track ? studio.track.fm || null : null
                ghosts: bottom.recorder.ghosts
                touched: bottom.recorder.touched
                playing: studio.engine.playing
                onEdit: changes => bottom.song.setFm(bottom.song.picked, changes)
                onStarted: bottom.song.beginGesture()
                onFinished: bottom.song.endGesture()
                onAudition: studio.hearChange(60)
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
                touched: bottom.recorder.touched
                engine: studio.engine
                playing: studio.engine.playing
                onEdit: changes => bottom.song.setTrack(bottom.song.picked, changes)
                onEditSound: changes => bottom.song.setSound(bottom.song.picked, changes)
                onStarted: bottom.song.beginGesture()
                onFinished: bottom.song.endGesture()
                onAudition: studio.hearChange(studio.track.kind === "drums" ? 36 : 60)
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
