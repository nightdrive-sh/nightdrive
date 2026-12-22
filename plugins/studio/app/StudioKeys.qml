import QtQuick
import "playhead.js" as Playhead

// Studio's keys (KeyHelp.qml lists them): the ⌘ shortcuts, and the plain keys Studio.qml's Keys.onPressed hands to
// pressed(). Its own file (#5355), out of Studio.qml, which does what they say. An Item, not a QtObject: a Shortcut
// finds its window through its parent item.
Item {
    id: keys
    required property Item studio
    required property QtObject song
    required property Item roll        // the pencil's roll (PianoRoll.qml)
    required property Item lane        // an audio track's lane (AudioLane.qml)
    required property Item sheet       // the key sheet (kit/KeySheet.qml)
    required property Item sections    // the song's sections (SectionStrip.qml)

    // With the songs open, ⌘Z takes back a song moved to the trash while its Undo shows (as Files' does)
    Shortcut { sequences: ["Ctrl+Z", "Meta+Z"]; onActivated: if (!(keys.studio.showSongs && keys.studio.toast.act())) keys.song.undo() }
    Shortcut { sequences: ["Ctrl+Shift+Z", "Meta+Shift+Z", "Ctrl+Y"]; onActivated: keys.song.redo() }
    Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: keys.studio.newSong() }
    Shortcut { sequences: ["Ctrl+O", "Meta+O"]; onActivated: keys.studio.openSongs() }
    Shortcut { sequences: ["Ctrl+E", "Meta+E"]; onActivated: keys.studio.exportSong() }
    Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: keys.studio.showSettings = !keys.studio.showSettings }
    // ⌘D duplicates the selected notes when there are some (#5278), else the track, as before
    Shortcut {
        sequences: ["Ctrl+D", "Meta+D"]; enabled: !keys.studio.panelOpen
        onActivated: keys.roll.sel.length ? keys.roll.duplicateSelected() : keys.song.duplicateTrack(keys.song.picked)
    }
    Shortcut { sequences: ["Ctrl+A", "Meta+A"]; enabled: !keys.studio.panelOpen; onActivated: keys.roll.selectAll() }
    // ⌘C and ⌘V come as Ctrl+Insert and Shift+Insert (hypr/bindings.lua: copy and paste in every app), Ctrl+C and
    // Ctrl+V as themselves
    Shortcut { sequences: ["Ctrl+C", "Meta+C", "Ctrl+Ins"]; enabled: !keys.studio.panelOpen && keys.roll.sel.length > 0; onActivated: keys.roll.copySelected() }
    // ⌘X: its ⌘V is a copy of their own, as the notes it would link to are gone (regions.js pasteLinked)
    Shortcut { sequences: ["Ctrl+X", "Meta+X"]; enabled: !keys.studio.panelOpen && keys.roll.sel.length > 0
               onActivated: { keys.roll.copySelected(); keys.roll.deleteSelected() } }
    // ⌘V pastes a copy linked to the notes copied, ⌘⌥V one of their own (#5323; ⌘⇧V is the desktop's clipboard history)
    Shortcut { sequences: ["Ctrl+V", "Meta+V", "Shift+Ins"]; enabled: !keys.studio.panelOpen && keys.roll.clip.length > 0; onActivated: keys.roll.paste() }
    Shortcut { sequences: ["Ctrl+Alt+V", "Meta+Alt+V"]; enabled: !keys.studio.panelOpen && keys.roll.clip.length > 0; onActivated: keys.roll.pastePlain() }
    Shortcut { sequences: ["Ctrl+Backspace", "Meta+Backspace"]; enabled: !keys.studio.panelOpen; onActivated: keys.song.removeTrack(keys.song.picked) }

    // A key the window has: done here, or handed to the key sheet (? and the shared keys' help)
    function pressed(e) {
        const s = studio, roll = keys.roll, lane = keys.lane, song = keys.song, engine = s.engine
        s.look.moved(e)
        if (sheet.shown) { sheet.shown = false; e.accepted = true; return }
        const k = e.key, t = e.text
        // Ctrl ← →: the marker a bar along, from one bar number to the next, selected notes or not (#5354; ⌘ ← → are
        // the desktop's, a window's focus)
        if ((e.modifiers & Qt.ControlModifier) && (k === Qt.Key_Left || k === Qt.Key_Right)) {
            stepMarker(k === Qt.Key_Right ? 1 : -1, true); e.accepted = true; return
        }
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) { sheet.pressed(e); return }
        // Over an open panel (Songs, Settings, Scale) a letter it doesn't have isn't the song's behind it: h hid a track
        // and s soloed one out of sight (#5667). Space still plays
        if (s.panelOpen && k !== Qt.Key_Space) { sheet.pressed(e); return }
        // Esc during recording's count-in cancels it, before the selection's or a clip's Esc (#5378)
        if (k === Qt.Key_Escape && s.counting) { s.stop(); e.accepted = true; return }
        if (roll.sel.length && selectionKey(e)) { e.accepted = true; return }
        if (s.audioTrack && lane.sel >= 0 && clipKey(e)) { e.accepted = true; return }
        if (k === Qt.Key_Space) s.play()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) s.restart()   // a field with focus (a name) takes it first
        else if (k === Qt.Key_Home) { s.marker = 0; if (!engine.playing) engine.send({ cmd: "locate", beat: 0 }) }
        else if (k === Qt.Key_Left || k === Qt.Key_Right) stepMarker(k === Qt.Key_Right ? 1 : -1, (e.modifiers & Qt.ShiftModifier) !== 0)
        else if (k === Qt.Key_Up || t === "k") song.pick(song.picked - 1)
        else if (k === Qt.Key_Down || t === "j") song.pick(song.picked + 1)
        else if (t === "r" || t === "R") s.record()
        else if (t === "c") s.toggleMetronome()
        else if (t === "a") s.toggleArm()
        else if (t === "b") s.splitClip()
        else if (t === "e") s.showPage(s.effectsPage ? "sound" : "effects")
        else if (t === "x") s.toggleMixer()
        else if (t === "m" && s.track) song.setTrack(song.picked, { mute: !s.track.mute })
        else if (t === "s" && s.track) song.setTrack(song.picked, { solo: !s.track.solo })
        else if (t === "h" && s.track) s.toggleHidden(song.picked)
        else if (t === "l") song.setSong({ loopStart: 0, loopEnd: 0 })
        else if (t === "L") sections.loopAt(engine.playing ? engine.beat : s.marker)
        else if (t === "n") s.newSong()               // the apps' shared n (kit/SharedKeys.js), as ⌘N
        // The roll's tools (#5381): d draw, v select, as a drawing app's pen and arrow (Studio deletes with Del and
        // pastes with ⌘V, so the shared d and v are free here: kit/SharedKeys.js)
        else if (t === "d") s.setTool("draw")
        else if (t === "v") s.setTool("select")
        else if (t === "q") quantize()
        else if (t === "Q") humanize()
        else if (t >= "1" && t <= "4") s.grid = [1, 0.5, 0.25, 0.125][parseInt(t) - 1]
        // The zoom of the view in sight: an audio track's lane or the roll
        else if (t === "+" || t === "=") (s.audioTrack ? lane : roll).zoomBy(1)
        else if (t === "-") (s.audioTrack ? lane : roll).zoomBy(-1)
        else if (t === "0") (s.audioTrack ? lane : roll).fitBars()   // 4 whole bars (#5380)
        else { sheet.pressed(e); return }
        e.accepted = true
    }

    // With notes selected, the arrows move them instead of picking a track, and Delete, ⌫ and Esc are theirs (#5278)
    function selectionKey(e) {
        const k = e.key, shift = (e.modifiers & Qt.ShiftModifier) !== 0
        if (k === Qt.Key_Left || k === Qt.Key_Right) roll.nudge(k === Qt.Key_Right ? 1 : -1)
        else if (k === Qt.Key_Up || k === Qt.Key_Down) roll.transpose(k === Qt.Key_Up ? 1 : -1, shift)
        else if (k === Qt.Key_Delete || k === Qt.Key_Backspace) roll.deleteSelected()
        else if (k === Qt.Key_Escape) roll.clearSelection()
        else if (e.text === "u") { if (!roll.unlinkSelected()) studio.say("No linked copy selected") }
        else if (e.text === "f") studio.noteEffect()           // an effect of their own (#5367)
        else return false
        return true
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

    // A picked clip on an audio track's lane: Delete and ⌫ delete it, Esc lets it go (#5318)
    function clipKey(e) {
        if (e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace) lane.deleteSelected()
        else if (e.key === Qt.Key_Escape) lane.sel = -1
        else return false
        return true
    }
}
