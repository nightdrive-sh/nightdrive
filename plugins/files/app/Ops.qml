import QtQuick
import "Format.js" as Format
import "OpWords.js" as OpWords

// Files' changes, each run as lib/cli.py's command in a process of its own: copy and move (paste, a drop), trash,
// rename, new, compress, extract, and the trash's restore and delete. A change's result names its undo (cli.py's "undo"), which the toast's
// Undo and ⌘Z run. A copy or move that takes a while (OpRun) is among shown until it ends: a row at the sidebar's foot with
// a Stop of its own, never a toast over the header, which jumped with each file's name (#6170). Those other windows began, and
// those whose window is gone, are among them too (OpKept, from Running's records), and the end of one whose window is gone
// is told here, with its Undo (ended, #6172).
// The arguments go on stdin (cli.py --args-from -), never argv: 20 000 paths pass ARG_MAX, and a process that doesn't
// start calls no onExited, so the change did nothing and said nothing (#4722). One that fails to start all the same
// (no python3) is told through then, as a failure is.
QtObject {
    id: root
    required property var app             // the window: helper, say(), offer(), toast, done(result) to pick what came
    property var undos: []                // newest last: [{ undo: [cli args], said }]
    readonly property int undoDepth: 30

    readonly property Component runner: Component { OpRun {} }
    readonly property Component keeper: Component { OpKept {} }
    // What is under way and has taken long enough to show: this window's own, the oldest first, then the others'; under
    // them the drives' uploads (Uploads)
    property var mine: []
    property var others: []
    readonly property var jobs: others.length ? mine.concat(others) : mine
    property var uploads: null            // the window's Uploads
    readonly property var shown: jobs.concat(uploads ? uploads.rows : [])
    readonly property var running: app.manager.running || null     // none in the apps' Open window (picker.qml)
    function show(p) { mine = mine.concat([p]); if (running && app.manager.windows.length > 1) running.look() }
    function gone(p) { going--; if (mine.indexOf(p) >= 0) mine = mine.filter(x => x !== p) }
    property int going: 0                 // under way, on show or not yet
    // The helpers of the changes this window began, by which it knows its own records; kept a while after their end, as a
    // record is seen that much later
    property var pids: []
    function own(pid) { pids = pids.concat([pid]).slice(-50) }
    readonly property var records: running ? running.records : []
    onRecordsChanged: {
        const were = others || []            // the first records may come before the rest is made
        const now = records.filter(r => pids.indexOf(r.by) < 0).map(r => {
            const o = were.find(x => x.key === r.id) || keeper.createObject(root, { ops: root, key: r.id, about: r.about, label: r.label })
            o.at(r)
            return o
        })
        if (now.length !== were.length || now.some((o, i) => o !== were[i])) others = now
        for (const o of were) if (now.indexOf(o) < 0) o.destroy()
    }
    // One over that nobody was told of: said here as its own window would have
    function ended(r) { over(r.verb, r.about, r.result, r.why) }
    // A folder as the sidebar calls it, else by its own name
    function placeName(p) {
        const e = app.places.entries.find(x => x.path === p)
        return e ? e.name : p === app.home ? "Home" : Format.base(p)
    }
    // The folder they are all in, "" when they come from many (a search's results)
    function from(paths) {
        const dir = Format.parent(paths[0])
        return paths.every(p => Format.parent(p) === dir) ? dir : ""
    }
    function run(args, then, label, onProgress, about) {
        const p = runner.createObject(root, { ops: root, command: ["python3", app.helper, "--args-from", "-"], args: args,
                                              then: then, label: label || "", onProgress: onProgress || null, about: about || {} })
        going++
        p.start()
    }

    function count(n, one) { return OpWords.count(n, one) }

    // A change done: what it says (said, else OpWords by its command), its Undo, and the window told (which picks what it
    // made and reads the places again)
    function change(args, label, about, said) {
        run(args, (d, why) => over(args[0], about || {}, d, why, said), label, null, about)
    }
    function over(verb, about, d, why, said) {
        const at = about.to || about.at
        if (!d) app.say(why, true)
        // Failed partway (fsops.copy, move, trash): the error is said, with Undo for what was done before it
        else if (d.error && d.undo) remember({ undo: d.undo }, d.error, true)
        else if (d.error) app.say(d.error, true)
        else {
            const s = d.stopped ? OpWords.stopped(verb, about, d) : said || OpWords.done(verb, about, d)
            if (d.undo) remember({ undo: d.undo }, s); else app.say(s)
        }
        app.changed(d)
        if (at && uploads) uploads.changedIn(at)
    }
    function remember(step, said, danger) {
        undos = undos.concat([step]).slice(-undoDepth)
        app.offer(said, () => undo(step), danger)
    }
    // What a move-back is of, as jobs.py's about: NEW OLD …
    function backOf(pairs) {
        const now = pairs.filter((p, i) => i % 2 === 0), to = from(pairs.filter((p, i) => i % 2 === 1))
        return to ? { to: to, from: from(now) } : { what: now.length + " items", from: from(now) }
    }
    function undo(which) {
        const step = which || undos[undos.length - 1]
        if (!step) { app.say("Nothing to undo"); return }
        undos = undos.filter(x => x !== step)
        // Between disks it copies all back, which takes as long as the move did: a row, a Stop and an end as a move's (#6174)
        if (step.undo[0] === "move-back") { change(step.undo, "Moving back", backOf(step.undo.slice(2)), "Undone"); return }
        run(step.undo, (d, why) => {
            const left = d && d.left && d.left.length ? d.left : []
            app.say(!d ? why : left.length && d.why ? d.why : left.length ? "Not undone: " + left.join(", ") + " has changed since" : "Undone", !d || left.length > 0)
            app.changed(d)
        })
    }

    function copy(paths, into) {
        if (paths.length) change(["copy", "--into", into, "--"].concat(paths), "Copying", { to: into, from: from(paths) })
    }
    function move(paths, into) {
        if (paths.length) change(["move", "--into", into, "--"].concat(paths), "Moving", { to: into, from: from(paths) })
    }
    // A drag from Files let go on a folder: moved on the same disk, copied onto another
    function drop(paths, into) {
        if (paths.length) change(["drop", "--into", into, "--"].concat(paths), "Moving", { to: into, from: from(paths) })
    }
    // c and ⏎ on an archive (pack.py, unpack.py)
    function compress(paths, into, name, format) {
        if (paths.length) change(["compress", "--into", into, "--name", name, "--format", format, "--"].concat(paths), "Compressing",
                                 { what: name, at: into, from: from(paths) })
    }
    function extract(path) { change(["extract", "--", path], "Extracting", { what: Format.base(path), at: Format.parent(path) }) }
    // p after c in an archive (Archive, lib/members.py): only those members, under unpack.py's rules
    function extractMembers(archive, members, into) {
        change(["extract-members", archive, "--into", into, "--"].concat(members), "Extracting", { to: into, from: archive })
    }
    // A version from the backup (VersionsPanel, lib/versions.py): beside the present one, or in its place, which then
    // is in the trash and Undo trades them back
    function restoreVersion(snapshot, path, replace) {
        change(["version-restore"].concat(replace ? ["--replace"] : [], ["--", snapshot, path]), "Restoring",
               { what: Format.base(path), at: Format.parent(path) })
    }
    function trash(paths) {
        if (paths.length) change(["trash", "--"].concat(paths), "", null, "Moved " + count(paths.length, Format.base(paths[0])) + " to the trash")
    }
    // "--" before the names: a name that starts with a dash is a name, not an option cli.py refuses
    function rename(path, name) { change(["rename", "--", path, name], "", null, "Renamed to " + name) }
    function create(folder, name, isDir) {
        change(["new"].concat(isDir ? ["--dir"] : [], ["--", folder, name]), "", null, (isDir ? "New folder " : "New file ") + name)
    }
    // The trash's own: back where they were (Undo trashes them again), and for good (no undo: AppConfirm asks first)
    function restore(ids) {
        run(["restore", "--"].concat(ids), (d, why) => {
            if (!d) { app.say(why, true); return }
            if (d.restored.length) remember({ undo: ["trash", "--"].concat(d.restored) }, "Put back " + count(d.restored.length, Format.base(d.restored[0])))
            if (d.left.length) app.say("Not put back: " + d.left.join(", "), true)
            app.changed(d)
        })
    }
    // One that couldn't be deleted doesn't stop the rest: the message says how many stayed and the first's reason
    function deleted(d, done) {
        if (!d.left || !d.left.length) return done
        return (d.deleted ? "Deleted " + count(d.deleted, "1 item") + "; " : "") + count(d.left.length, "1 item")
            + (d.left.length === 1 ? " stays" : " stay") + " in the trash (" + d.error + ")"
    }
    function remove(ids) {
        run(["delete", "--"].concat(ids), (d, why) => {
            app.say(d ? deleted(d, "Deleted " + count(d.deleted, "1 item")) : why, !d || !!(d.left && d.left.length))
            app.changed(d)
        })
    }
    function empty() {
        run(["trash-empty"], (d, why) => {
            app.say(d ? deleted(d, "Trash emptied") : why, !d || !!(d.left && d.left.length))
            app.changed(d)
        })
    }
}
