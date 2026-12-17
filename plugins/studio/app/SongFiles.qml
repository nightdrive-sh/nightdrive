import QtQuick
import Quickshell.Io

// The load menu's work on song files (#5301): duplicate, rename, move to the trash and Undo, through songfiles.py.
//
// The engine saves the open song (Song.save) on its own stdin queue, so a save sent a moment before a rename or a
// trash could still land after it and bring the old file back. Each job therefore waits for an answer to a "songs"
// it asked after its own last save: the engine answers in order, so by then every save sent before is done. A song
// being renamed or trashed is held meanwhile (its path empty), so nothing is saved to it on the way; a deleted one
// stays so, and is never saved back, not on quit either.
Item {
    id: files
    required property QtObject engine
    required property QtObject song
    required property Item studio            // songList, newSong, openOther, stop, toast
    required property string folder

    readonly property string script: decodeURIComponent(Qt.resolvedUrl("songfiles.py").toString().replace(/^file:\/\//, ""))
    property int asked: 0                    // "songs" sent to the engine now running, and answered
    property int got: 0
    property var queue: []                   // [{ args, need, then }]: need, the answer to wait for
    property var job: null
    property var gone: []                    // songs this window moved to the trash: the list may still have them
    signal failed(string text)
    signal pick(string path)                 // the list's cursor goes to this song once the list has it

    // Every "songs" goes through here, so the answers can be counted
    function askSongs() {
        if (!engine.ready) return           // none would come: and with no engine, no save is on its way either
        asked++
        engine.send({ cmd: "songs", path: folder })
    }
    function songsCame() { if (got < asked) got++; next() }
    // The engine started again: what the one before was asked won't be answered. Studio saves the song to it anew and
    // then asks for the songs (Studio.onStarted): the jobs waiting wait for that first answer
    function restarted() {
        got = asked = 0
        queue = queue.map(j => Object.assign(j, { need: 1 }))
    }

    function run(args, then) {
        const need = engine.ready ? asked + 1 : 0
        askSongs()
        queue = queue.concat([{ args: args, need: need, then: then }])
        next()
    }
    function next() {
        if (job || !queue.length || got < queue[0].need) return
        job = queue[0]
        queue = queue.slice(1)
        proc.command = ["python3", "-I", script].concat(job.args)
        proc.running = true
    }

    function nameOf(path) { return path.replace(/^.*\//, "").replace(/\.studio$/, "") }

    // ---- What the menu does

    // Not opened: the copy is picked in the list, the song open now stays open
    function duplicate(path) {
        if (path === song.path) song.flush()
        run(["duplicate", path], r => {
            if (!r) return
            askSongs()
            files.pick(r.path)
            studio.toast.show("Duplicated as " + r.name)
        })
    }

    function rename(path, name) {
        name = name.trim()
        if (!name || name === nameOf(path)) return
        const open = path === song.path
        if (open) { song.flush(); song.path = "" }
        run(["rename", path, name], r => {
            // Still held (no other song opened meanwhile), or opened meanwhile: a load sent before the rename came
            // back with its old name
            if (open && song.path === "" || song.path === path) {
                if (r) song.renamed(r.path, r.name)
                else { song.path = path; song.save() }
            }
            if (!r) return
            askSongs()
            files.pick(r.path)
        })
    }

    // To the trash at once, with Undo (as Files' ⌘⌫): its WAV and the takes only it uses go with it. The open song is let go first and another
    // opens in its place (the newest left, or a new one when none is)
    function trash(path) {
        const open = path === song.path
        // A take being recorded into it lands in the song first, so it goes along too, not left behind unused
        const takes = studio.audioTakes
        if (open && takes && takes.busy) { if (takes.recording) studio.stop(); takes.finish(() => files.trash(path)); return }
        const name = nameOf(path)
        // Another song open: its last edit on disk first, and every take it may still need (Undo, Revert) kept
        if (!open) song.flush()
        const keep = open ? [] : filesInUse()
        if (open) {
            if (studio.recording || studio.counting) studio.stop()
            song.saveTimer.stop()
            song.path = ""
        }
        run(keep.reduce((a, f) => a.concat(["--keep", f]), ["trash", path]), r => {
            // Still held: no other song was opened or made meanwhile, which stays open then
            const held = open && song.path === ""
            if (!r) {
                if (held) { song.path = path; song.save() }
                return
            }
            gone = gone.concat([path])
            // Opened meanwhile (a load sent before the trash): let go now, and another opens in its place too
            const opened = song.path === path
            if (opened) { song.saveTimer.stop(); song.path = "" }
            if (held || opened) studio.openOther(path)
            askSongs()
            const ids = r.items.map(i => i.id).filter(i => !!i)
            const undo = ids.length === r.items.length
            studio.toast.show("Moved " + name + " to the trash", undo ? { action: "Undo", run: () => files.restore(ids, open || opened ? path : "", path) } : {})
        })
    }

    // The clips' files the open song uses or can get back: now, in its undo and redo steps and as it was opened
    function filesInUse() {
        const seen = {}
        const add = p => { for (const t of (p && p.tracks) || []) for (const c of t.clips || []) if (c.file) seen[c.file] = true }
        add(song.project)
        for (const s of song.undoStack.concat(song.redoStack, song.opened ? [song.opened] : [])) add(JSON.parse(s))
        return Object.keys(seen)
    }

    // Undo: back where they were; a song that was open opens again, the one opened in its place saved first
    function restore(ids, reopen, path) {
        run(["restore"].concat(ids), r => {
            if (!r) return
            gone = gone.filter(p => p !== path)
            askSongs()
            files.pick(path)
            if (reopen) studio.reopen(reopen)
        })
    }

    Process {
        id: proc
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            const j = files.job
            files.job = null
            let r = null
            try { r = JSON.parse(out.text) } catch (e) {}
            if (code !== 0 || !r || r.error) {
                files.failed(r && r.error ? r.error : (err.text.trim().split("\n").pop() || "songfiles.py failed (" + code + ")"))
                r = null
            }
            if (j && j.then) j.then(r)
            files.next()
        }
    }
}
