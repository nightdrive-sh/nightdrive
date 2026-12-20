import QtQuick
import qs
import qs.kit
import "music.js" as Music

// The bar over the roll: the grid the pencil snaps to and the scale it draws in at the left, Play in the middle with
// ⏮ before it and Record, the metronome and where the song is after it, the song's own buttons at the right. As high
// as the sidebar's title, so the two line up. One family of controls (#5312): all 36 high and quiet (no ground or edge
// until the pointer is on them) but Play, the one strong button; nothing moves while it plays (#5308): Play is as wide
// as Stop and the position keeps one width. The tempo is in the song's settings (⌘,), live while it plays.
Item {
    id: bar
    objectName: "transport"
    required property QtObject c
    property var project: null
    property real beat: 0
    property bool playing: false
    property bool recording: false
    property bool canRecord: false
    // Recording's count-in (#5378): under way, the beats left in its bar (4 3 2 1), and the setting (bars: 0 Off, 1, 2)
    property bool counting: false
    property int countLeft: 0
    property int countIn: 1
    // For pictures (IPC showCounting): the count drawn as if under way at that many beats left
    property int previewCount: 0
    readonly property bool shownCounting: counting || previewCount > 0
    readonly property int shownCount: counting ? countLeft : previewCount
    property bool metronome: false
    property real metronomeVolume: 0.6
    property real grid: 0.25
    property string tool: "draw"            // the roll's tool (#5381): draw or select
    // For checks and pictures (IPC showPlaying): the bar drawn as if playing at previewBeat, with no engine to play
    property bool previewPlaying: false
    property real previewBeat: 0
    readonly property bool shownPlaying: playing || previewPlaying
    readonly property real shownBeat: previewPlaying && !playing ? previewBeat : beat
    signal play()
    signal stop()
    signal restart()
    signal record()
    signal toggleMetronome()
    signal setMetronomeVolume(real volume)
    signal setCountIn(int bars)
    signal setGrid(real beats)
    signal setTool(string tool)
    signal openScale()
    signal openSettings()
    signal openSongs()
    signal exportSong()
    signal undo()
    signal redo()

    readonly property int bpb: project ? project.beatsPerBar : 4
    readonly property var scale: project && project.scale ? project.scale : { root: 0, mode: "chromatic" }
    // A narrow bar drops undo and redo, which have their keys; a compact one (a 720 window) shows Play's glyph alone
    readonly property bool narrow: width < 900
    readonly property bool compact: width < 600

    // Play's two states measured, never shown: the button takes the wider, so Stop doesn't push what follows
    AppButton { id: playMeasure; visible: false; c: bar.c; large: true; strong: true; glyph: "play"; label: "Play" }
    AppButton { id: stopMeasure; visible: false; c: bar.c; large: true; strong: true; glyph: "square"; label: "Stop" }
    // The position's widest likely value (bar 100 and on still fits a few pixels' slack): with figures of one width
    // (tnum) the readout keeps its place as the beats tick
    TextMetrics { id: posMeasure; text: "888.8"; font.family: bar.c.font; font.pixelSize: Theme.size.large; font.features: { "tnum": 1 } }

    // Each control's x in the bar, for checks that nothing moves between Play and Stop
    function layout() {
        const out = {}
        const walk = it => {
            for (let i = 0; i < it.children.length; i++) {
                const k = it.children[i]
                if (!k.visible) continue
                if (k.objectName) out[k.objectName] = Math.round(k.mapToItem(bar, 0, 0).x)
                else walk(k)
            }
        }
        walk(bar)
        return out
    }

    // What the pencil snaps to: the four straight grids (keys 1–4, shown as caps), then the triplets. As AppSelect's
    // menu, the keys start on the one in use, which marks it
    function openGrid() {
        const at = Music.GRIDS.findIndex(g => Math.abs(bar.grid - g.beats) < 1e-6)
        gridMenu.open(gridPick, Music.GRIDS.map((g, i) => ({
            text: i < 4 ? g.name : g.name.replace(" T", " triplet"), beats: g.beats,
            keys: i < 4 ? String(i + 1) : "", line: i === 4
        })), Math.max(0, at))
    }
    AppMenu {
        id: gridMenu
        c: bar.c
        search: false
        glyphs: false
        menuWidth: 220
        offsetX: 0
        onPicked: item => bar.setGrid(item.beats)
        // The caps it shows work in it too: 1–4 pick that grid and close, as they do on the roll
        keyFilter: e => {
            if (e.text >= "1" && e.text <= "4" && e.text.length === 1 && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
                bar.setGrid(Music.GRIDS[parseInt(e.text) - 1].beats)
                gridMenu.close()
                e.accepted = true
            }
        }
    }
    // The count-in's choice: a right click on Record or the metronome, the setting beside the metronome's volume
    function openCountIn(anchor) {
        countMenu.open(anchor, [0, 1, 2].map(n => ({ text: n === 0 ? "No count-in" : "Count in " + n + (n === 1 ? " bar" : " bars"), bars: n })),
                       bar.countIn)
    }
    AppMenu {
        id: countMenu
        c: bar.c
        search: false
        glyphs: false
        menuWidth: 200
        offsetX: 0
        onPicked: item => bar.setCountIn(item.bars)
    }
    readonly property string countText: countIn === 0 ? "no count-in" : "count-in " + countIn + (countIn === 1 ? " bar" : " bars")

    readonly property var gridNow: Music.GRIDS.find(g => Math.abs(bar.grid - g.beats) < 1e-6) || null

    // The roll's tools, the grid and the scale at the left: the tools a segmented pair of glyphs (#5381), the others
    // quiet menus
    Row {
        id: left
        anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        AppSegments {
            id: toolPick
            objectName: "tool"
            anchors.verticalCenter: parent.verticalCenter
            c: bar.c
            large: true
            compact: true
            current: bar.tool === "select" ? 1 : 0
            options: [
                { label: "Draw", glyph: "pencil", tip: "Draw: a click makes a note, a drag draws or moves one", keys: "d" },
                { label: "Select", glyph: "mouse-pointer", tip: "Select: a click picks a note, a drag on the empty grid boxes notes", keys: "v" }]
            onPicked: i => bar.setTool(i === 1 ? "select" : "draw")
        }
        Item { width: 6; height: 1 }
        MenuPick {
            id: gridPick
            objectName: "grid"
            c: bar.c
            text: bar.gridNow ? bar.gridNow.name : "Grid"
            tip: "Grid: what the pencil snaps to"
            keys: "1–4"
            onClicked: bar.openGrid()
        }
        MenuPick {
            objectName: "scale"
            c: bar.c
            // The room up to ⏮, so a long scale's name ends in an ellipsis rather than under it; where there is
            // too little room for a word (a window under ~600, where the bar has no room for all) it goes rather than lie under it
            readonly property real room: restartButton.x - 10 - left.x - gridPick.x - gridPick.width - left.spacing
            visible: room >= 56
            maxWidth: room
            text: bar.scale.mode === "chromatic" ? "All notes" : Music.NAMES[bar.scale.root] + " " + Music.scaleOf(bar.scale.mode).name.toLowerCase()
            tip: "Scale: the notes the roll shows"
            onClicked: bar.openScale()
        }
    }

    // Play in the bar's middle, the one strong control; ⏮ at its left, Record, the metronome and where the song is at its
    // right, all quiet icons as the song's buttons. Play keeps the wider of its two widths, so nothing moves as it plays
    AppButton {
        id: playButton
        objectName: "play"
        // In the middle, unless a bar narrower than 720's would put what follows it under the song's buttons: then
        // as far left as they need, the scale's name eliding before ⏮
        x: Math.round(Math.min((bar.width - width) / 2, songButtons.x - 8 - bar.rightIcons - 6 - width))
        anchors.verticalCenter: parent.verticalCenter
        width: bar.compact ? 36 : Math.ceil(Math.max(playMeasure.fullWidth, stopMeasure.fullWidth))
        c: bar.c
        large: true
        compact: bar.compact
        glyph: bar.shownPlaying ? "square" : "play"
        label: bar.shownPlaying ? "Stop" : "Play"
        strong: true
        tip: bar.shownPlaying ? "Stop (twice: silence everything)" : "Play from the marker"
        keys: "Space"
        tipAlign: "left"
        onClicked: bar.playing ? bar.stop() : bar.play()
    }
    // The kit's icon buttons at the large buttons' height, their glyph as AppBarButton large's (16)
    AppIconButton {
        id: restartButton
        objectName: "restart"
        anchors.right: playButton.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
        c: bar.c
        glyph: "skip-back"
        tip: "Play from the start (or the loop's start)"
        keys: "⏎"
        onClicked: bar.restart()
    }
    Row {
        id: right
        anchors.left: playButton.right; anchors.leftMargin: 6; anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        AppIconButton {
            id: recordButton
            objectName: "record"
            visible: bar.canRecord || bar.previewCount > 0
            implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
            c: bar.c
            glyph: "circle"
            glyphColor: bar.recording || bar.shownCounting ? bar.c.danger : bar.c.dim
            tip: bar.counting ? "Counting in: stop (Esc)" : bar.recording ? "Stop recording"
                 : "Record the MIDI keyboard into the track (" + bar.countText + "; right click: change)"
            keys: "r"
            onClicked: bar.record()
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: bar.openCountIn(recordButton) }
            // Pulses while it counts in, steady once it records
            SequentialAnimation on opacity {
                running: bar.shownCounting
                loops: Animation.Infinite
                onRunningChanged: if (!running) recordButton.opacity = 1
                NumberAnimation { to: 0.3; duration: 250; easing.type: Easing.InOutQuad }
                NumberAnimation { to: 1; duration: 250; easing.type: Easing.InOutQuad }
            }
        }
        // The metronome (#5300): its glyph lit while on; the wheel over it sets its volume, which its tip tells
        AppIconButton {
            id: metronomeButton
            objectName: "metronome"
            implicitWidth: 36; implicitHeight: 36; radius: 18; glyphSize: 16
            c: bar.c
            glyph: "metronome"
            glyphColor: bar.metronome ? bar.c.accent : bar.c.dim
            hoverGlyphColor: bar.metronome ? bar.c.accent : bar.c.text
            tip: (bar.metronome ? "Metronome off" : "Metronome: a click on each beat while playing")
                 + " (scroll: volume " + Math.round(bar.metronomeVolume * 100) + "%; right click: " + bar.countText + ")"
            keys: "c"
            onClicked: bar.toggleMetronome()
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: bar.openCountIn(metronomeButton) }
            // Only up or down: a sideways swipe (y 0) changes nothing
            WheelHandler {
                onWheel: w => w.angleDelta.y !== 0 && bar.setMetronomeVolume(Math.round(Math.max(0.1, Math.min(1, bar.metronomeVolume + (w.angleDelta.y > 0 ? 0.1 : -0.1))) * 10) / 10)
            }
        }
        Item { width: 8; height: 1 }
        // Where the song is: bar and beat. Shown where it fits before the song's buttons
        Text {
            objectName: "position"
            visible: bar.positionFits
            anchors.verticalCenter: parent.verticalCenter
            width: Math.ceil(posMeasure.advanceWidth)
            // Counting in: the beats left before recording begins, in Record's red
            text: bar.shownCounting ? String(bar.shownCount)
                  : (Math.floor(bar.shownBeat / bar.bpb) + 1) + "." + (Math.floor(bar.shownBeat % bar.bpb) + 1)
            font.family: bar.c.font; font.pixelSize: Theme.size.large; font.features: { "tnum": 1 }
            font.weight: bar.shownCounting ? Font.DemiBold : Font.Normal
            color: bar.shownCounting ? bar.c.danger : bar.shownPlaying ? bar.c.title : bar.c.dim
        }
    }
    // Measured from the parts' own widths, not the row's, which the position is part of
    readonly property real rightIcons: (canRecord || previewCount > 0 ? 38 : 0) + 36
    readonly property bool positionFits: playButton.x + playButton.width + 6 + rightIcons + 2 + 8
                                         + posMeasure.advanceWidth + 12 <= songButtons.x

    // The song's buttons, quiet icons as Notes' and Mail's bars (AppBarButton large), close together as theirs. A
    // narrow bar drops undo and redo, which have their keys
    Row {
        id: songButtons
        objectName: "songButtons"
        anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        AppBarButton { visible: !bar.narrow; large: true; c: bar.c; glyph: "undo-2"; tip: "Undo"; keys: "⌘Z"; tipAlign: "right"; onClicked: bar.undo() }
        AppBarButton { visible: !bar.narrow; large: true; c: bar.c; glyph: "redo-2"; tip: "Redo"; keys: "⌘⇧Z"; tipAlign: "right"; onClicked: bar.redo() }
        AppBarButton { large: true; c: bar.c; glyph: "sliders-horizontal"; tip: "Song: name, tempo, length"; keys: "⌘,"; tipAlign: "right"; onClicked: bar.openSettings() }
        AppBarButton { large: true; c: bar.c; glyph: "folder-open"; tip: "Songs"; keys: "⌘O"; tipAlign: "right"; onClicked: bar.openSongs() }
        AppBarButton { large: true; c: bar.c; glyph: "download"; tip: "Export: save the song as a WAV file"; keys: "⌘E"; tipAlign: "right"; onClicked: bar.exportSong() }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: bar.c.divider }
}
