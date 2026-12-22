import QtQuick
import qs.kit
import "playhead.js" as Playhead

// What the window's keys do (KeyHelp.qml lists them): the shared ones by the kit's AppKeys, a DAW's own beside them. Most
// letters are its own here, by the exceptions in kit/SharedKeys.js. Studio.qml does what they say. The keys act on one of
// three places: the song, the songs over it (⌘O), or another panel over it (Song's settings, the scale).
AppKeys {
    id: keys
    required property Item studio
    required property QtObject song
    required property Item roll        // the pencil's roll (PianoRoll.qml)
    required property Item lane        // an audio track's lane (AudioLane.qml)
    required property Item sections    // the song's sections (SectionStrip.qml)
    property Item songs: null          // the list of songs (SongsPanel.qml)

    // Songs' only with the keys in it: Song's settings may be open over or under it
    readonly property bool atSongs: {
        let i = Window.activeFocusItem
        while (i && i !== songs) i = i.parent
        return !!i
    }
    readonly property string place: atSongs && studio.showSongs ? "songs" : studio.panelOpen ? "panel" : "song"
    readonly property bool inSong: place === "song"
    readonly property bool inSongs: place === "songs"

    app: "studio"
    c: studio.look
    list: inSongs ? songs : studio
    marks: false                        // notes are selected in the roll, and only by it
    // The rows are the songs'. A track is picked in does.move: its row takes no pointer into account, as the keys are the roll's too
    rows: inSongs ? songs.songs : []
    index: inSongs ? songs.cursor : -1
    view: inSongs ? songs.view : null
    onPicked: i => songs.goTo(i)
    // Over an open panel a letter isn't the song's behind it: h hid a track and s soloed one out of sight (#5667)
    takes: t => place !== "panel" || !!ownKeys[t]
    inFields: ["undo"]                  // the song's, though Song's settings open with the keys in the name
    // In Songs ⌘⌫ and ⌘D come from where the focus is: a song's open menu keeps them from the song behind it
    asKeys: inSongs ? ["delete"] : []
    ownRepeats: ["+", "=", "-", "undo", "paste"]

    does: Object.assign({
        "new": () => studio.newSong(),
        // With the songs open, ⌘Z takes back a song moved to the trash while its Undo shows (as Files' does)
        undo: () => { if (!(studio.showSongs && studio.toast.act())) song.undo() },
        settings: () => studio.showSettings = !studio.showSettings,
        quit: () => studio.leave()
    }, inSong ? songDoes : inSongs ? songsDo : {})

    readonly property var songsDo: ({
        open: (s, i, t) => { if (t !== "→") songs.act("open", s) },
        rename: s => songs.act("rename", s),
        "delete": rows => songs.act("trash", rows[0]),
        close: () => songs.done()
    })
    readonly property var songDoes: ({
        move: d => song.pick(song.picked + d),
        // Home alone: gg and End have nothing to go to in a roll
        ends: (last, t) => { if (t === "Home") toStart() },
        select: t => t === "⌘a" ? roll.selectAll() : pass,
        copy: () => roll.copySelected(),
        // ⌘X: its ⌘V is a copy of their own, as the notes it would link to are gone (regions.js pasteLinked)
        cut: () => { roll.copySelected(); roll.deleteSelected() },
        // ⌘V alone, linked to the notes copied (#5323); not p
        paste: t => { if (t === "") roll.paste() },
        // Del the selected notes or clip, ⌘⌫ the track, never by a missed selection
        "delete": (rows, t) => t === "Del" ? remove() : song.removeTrack(song.picked),
        close: () => letGo()
    })

    // Everywhere, over the panels too. Ctrl ← →: the marker a bar along, from one bar number to the next, selected notes
    // or not (#5354; ⌘ ← → are the desktop's, a window's focus)
    readonly property var always: ({
        Space: () => studio.play(), "⇧Space": () => studio.play(),
        "Ctrl ←": e => barKey(e, -1), "Ctrl →": e => barKey(e, 1),
        "Ctrl ⇧←": e => barKey(e, -1), "Ctrl ⇧→": e => barKey(e, 1)
    })
    own: Object.assign({}, always, inSong ? songKeys : inSongs ? { "Ctrl D": () => songs.act("duplicate", songs.at()) } : {})
    readonly property var songKeys: ({
        "⏎": () => studio.restart(), "⇧⏎": () => studio.restart(), "⇧Home": () => toStart(),
        "←": () => across(-1, false), "→": () => across(1, false),
        "⇧←": () => across(-1, true), "⇧→": () => across(1, true),
        // With notes selected, the arrows move them instead of picking a track (#5278)
        "↑": () => transpose(1, false), "↓": () => transpose(-1, false),
        "⇧↑": () => transpose(1, true), "⇧↓": () => transpose(-1, true),
        "⌫": () => remove(), "⇧⌫": () => remove(), "⇧Del": () => remove(),
        u: () => { if (roll.sel.length && !roll.unlinkSelected()) studio.say("No linked copy selected") },
        f: () => { if (roll.sel.length) studio.noteEffect() },          // an effect of their own (#5367)
        r: () => studio.record(), "⇧R": () => studio.record(),
        c: () => studio.toggleMetronome(),
        a: () => studio.toggleArm(),
        b: () => studio.splitClip(),
        e: () => studio.showPage(studio.effectsPage ? "sound" : "effects"),
        x: () => studio.toggleMixer(),
        m: () => { if (studio.track) song.setTrack(song.picked, { mute: !studio.track.mute }) },
        s: () => { if (studio.track) song.setTrack(song.picked, { solo: !studio.track.solo }) },
        h: () => { if (studio.track) studio.toggleHidden(song.picked) },
        l: () => song.setSong({ loopStart: 0, loopEnd: 0 }),
        "⇧L": () => sections.loopAt(studio.engine.playing ? studio.engine.beat : studio.marker),
        // The roll's tools (#5381): d draw, v select, as a drawing app's pen and arrow
        d: () => studio.setTool("draw"),
        v: () => studio.setTool("select"),
        q: () => quantize(),
        "⇧Q": () => humanize(),
        "1": () => studio.grid = 1, "2": () => studio.grid = 0.5, "3": () => studio.grid = 0.25, "4": () => studio.grid = 0.125,
        // The zoom of the view in sight: an audio track's lane or the roll
        "+": () => shownView().zoomBy(1), "=": () => shownView().zoomBy(1), "-": () => shownView().zoomBy(-1),
        "0": () => shownView().fitBars()            // 4 whole bars (#5380)
    })

    // The ⌘ keys that aren't shared. With the key sheet up a key only closes it, as the kit's
    readonly property bool sheetUp: !!sheet && sheet.shown
    Shortcut { sequences: ["Ctrl+Shift+Z", "Meta+Shift+Z", "Ctrl+Y"]; enabled: !keys.sheetUp; onActivated: keys.song.redo() }
    Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: !keys.sheetUp; onActivated: keys.studio.openSongs() }
    Shortcut { sequences: ["Ctrl+E", "Meta+E"]; enabled: !keys.sheetUp; onActivated: keys.studio.exportSong() }
    // ⌘D duplicates the selected notes when there are some (#5278), else the track
    Shortcut {
        sequences: ["Ctrl+D", "Meta+D"]; enabled: !keys.sheetUp && keys.inSong
        onActivated: keys.roll.sel.length ? keys.roll.duplicateSelected() : keys.song.duplicateTrack(keys.song.picked)
    }
    // ⌘C and ⌘V come as Ctrl+Insert and Shift+Insert (hypr/bindings.lua: copy and paste in every app); Ctrl+C and
    // Ctrl+V as themselves are the kit's
    Shortcut { sequences: ["Ctrl+Ins"]; enabled: keys.inSong && !keys.sheetUp && keys.roll.sel.length > 0; onActivated: keys.roll.copySelected() }
    Shortcut { sequences: ["Shift+Ins"]; enabled: keys.inSong && !keys.sheetUp && keys.roll.clip.length > 0; onActivated: keys.roll.paste() }
    // A copy of their own (#5323; ⌘⇧V is the desktop's clipboard history)
    Shortcut { sequences: ["Ctrl+Alt+V", "Meta+Alt+V"]; enabled: keys.inSong && !keys.sheetUp && keys.roll.clip.length > 0; onActivated: keys.roll.pastePlain() }

    function shownView() { return studio.audioTrack ? lane : roll }
    function toStart() {
        studio.marker = 0
        if (!studio.engine.playing) studio.engine.send({ cmd: "locate", beat: 0 })
    }
    function barKey(e, dir) {
        if (!(e.modifiers & Qt.ControlModifier)) return pass
        stepMarker(dir, true)
    }
    function across(dir, bar) { if (roll.sel.length) roll.nudge(dir); else stepMarker(dir, bar) }
    function transpose(d, octave) {
        if (!roll.sel.length) return pass
        roll.transpose(d, octave)
    }
    // Delete and ⌫: the selected notes, else the picked clip on an audio track's lane (#5318)
    function remove() {
        if (roll.sel.length) roll.deleteSelected()
        else if (studio.audioTrack && lane.sel >= 0) lane.deleteSelected()
    }
    // Esc during recording's count-in cancels it, before it lets the selection or a clip go (#5378)
    function letGo() {
        if (studio.counting) studio.stop()
        else if (roll.sel.length) roll.clearSelection()
        else if (studio.audioTrack && lane.sel >= 0) lane.sel = -1
    }

    // q, ⇧Q (#5371): the selected notes, or with none the track's, to the grid or a little off it; a Launchkey's Quantise
    // too (Studio.qml). Nothing on an audio track, which has clips, not notes.
    // Not while the mouse is at work on the notes: the roll refuses a key's edit then (PianoRoll.edit), and it isn't
    // that the notes are on the grid or that there are none
    function quantize() {
        if (roll.mode !== "" || !studio.track || studio.audioTrack) return
        const scope = roll.sel.length ? "selected notes" : "track's notes"
        const r = roll.quantize()
        if (r === "half") studio.say("The " + scope + " half way to the grid: q again for all the way")
        else if (r === "full") studio.say("The " + scope + " on the grid")
        else studio.say(roll.work.length ? "On the grid already" : "No notes to quantize")
    }
    function humanize() {
        if (roll.mode !== "" || !studio.track || studio.audioTrack) return
        const p = studio.project, n = roll.humanize(60 / (p && p.tempo ? p.tempo : 120))
        studio.say(n ? n + (n === 1 ? " note" : " notes") + " humanized: a little off the grid, softer or louder" : "No notes to humanize")
    }

    // ← → with nothing selected (#5354): the marker a grid step along (⇧: a bar), kept in sight; playing, playback jumps
    function stepMarker(dir, bar) {
        const s = studio, engine = s.engine, p = s.project, size = bar ? (p ? p.beatsPerBar : 4) : s.grid
        s.marker = Playhead.step(engine.playing ? engine.beat : s.marker, dir, size, song.beats)
        if (engine.playing) engine.send({ cmd: "locate", beat: s.marker })
        const view = s.audioTrack ? lane : roll
        view.reveal(s.marker)
    }
}
