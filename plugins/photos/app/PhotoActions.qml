import QtQuick
import Quickshell
import Quickshell.Io
import "kit/FilePath.js" as FilePath
import "Words.js" as Words

// What can be done to photos and folders, for the keys, the header, the menus and a drag alike (Changes runs it), each
// told of in the toast with Undo, which ⌘Z does too. What can't be taken back asks first.
Item {
    id: root
    required property var store
    required property var grid
    required property var viewer
    required property var toast
    required property var confirm           // AppConfirm
    required property var prompt            // AppPrompt
    required property var movePanel
    required property var cloud             // Cloud.qml
    Changes { id: changes; store: root.store }
    readonly property alias busy: changes.busy

    readonly property bool inTrash: store.view === store.trash
    // The open photo, else the marked ones, else the picked one. A view just opened has the last one's photos until its
    // own come (store.ready): nothing is done to them under the new view's name
    function targets() {
        if (!store.ready) return []
        if (viewer.open) return viewer.photo ? [viewer.photo] : []
        const marked = grid.marks.rows(), p = grid.photos[grid.index]
        return marked.length ? marked : p ? [p] : []
    }
    readonly property var paths: photos => photos.map(p => p.file)
    function folderName(folder) { return folder || "Pictures" }

    // Whether they are all another computer's, whose library this one only looks at (Photos Cloud)
    function locked(photos) { return cloud.reads && photos.length > 0 && photos.every(p => !p.here) }
    function refused(photos) {
        if (locked(photos)) toast.show("Photos on " + cloud.writer + " changes this library, and this computer only looks at it", { danger: true })
        return locked(photos)
    }

    // Undo -------------------------------------------------------------------------------------------------------------
    property var undos: []                  // { id, back }, the latest last; id is the change's
    property var asked: []                  // the changes on their way, by id
    property var wanted: []                 // undos asked for meanwhile: a change's id, or null for the last one done
    property int lastId: 0
    property int current: 0                 // the change being told of
    property bool undoing: false
    // Every change goes through here. ⌘Z while one is on its way means that one, not the one before it, and waits for it
    function run(args, files, then) {
        const id = ++lastId
        if (!undoing) asked = asked.concat([id])
        changes.run(args, files, got => { current = id; asked = asked.filter(n => n !== id); then(got) })
    }
    function undo(id) {
        if (busy) {
            const which = id || asked.filter(n => !wanted.includes(n)).pop() || null
            if (which === null || !wanted.includes(which)) wanted = wanted.concat([which])
            return
        }
        const u = id ? undos.find(k => k.id === id) : undos[undos.length - 1]
        if (!u) return
        undos = undos.filter(k => k !== u)
        toast.hide()
        undoing = true
        u.back()
        undoing = false
    }
    // One that failed or can't be undone has none: then nothing is, rather than another change
    function undoWanted() {
        while (!busy && wanted.length) { const id = wanted[0]; wanted = wanted.slice(1); undo(id) }
    }
    function keep(back) { undos = undos.concat([{ id: current, back: back }]).slice(-50) }
    function undoAction() { const id = current; return { action: "Undo", run: () => undo(id) } }

    // How it went: what was done, with Undo (back), and what couldn't be
    function told(got, words, back) {
        if (got.error) { toast.show(got.error, { danger: true }); return }
        const n = got.done ? got.done.length : 0, bad = got.failed || []
        if (n && back) keep(back)
        const opts = n && back ? undoAction() : {}
        if (!bad.length) { if (n) toast.show(words(n), opts); return }
        opts.danger = true
        const why = bad.length === 1 ? Words.name(bad[0].file) + ": " + bad[0].why : Words.photos(bad.length) + ": " + bad[0].why
        toast.show((n ? words(n) + ". " : "") + "Not done: " + why, opts)
    }
    // A long one (a card's worth to another disk) says that it goes on
    Timer { id: slow; interval: 1200; onTriggered: if (changes.busy) root.toast.show("Working…", { busy: true }) }
    onBusyChanged: if (busy) slow.restart(); else { slow.stop(); if (toast.busy) toast.hide(); Qt.callLater(undoWanted) }

    // leaves: whether these photos are out of the view once it is done
    function change(args, files, leaves, then) {
        if (!files.length) return
        run(args, files, got => {
            // A wallpaper is another picture beside the photo, not where it went
            if (got.done && args[0] !== "wallpaper") follow(got.done)
            then(got)
        })
        if (leaves) store.drop(files)
        grid.marks.clear()
    }
    // The picked and the open photo are the same ones in their new places. Changes one after another add up until the
    // photos have come anew, and one moved twice is followed to its last place
    function follow(pairs) {
        const to = {}, m = {}
        for (const [was, now] of pairs) if (now) to[was] = now
        for (const f in grid.became) m[f] = to[grid.became[f]] || grid.became[f]
        grid.became = Object.assign(m, to)
    }
    Connections { target: root.store; function onUpToDate() { if (!root.busy) root.grid.became = ({}) } }

    // Photos -----------------------------------------------------------------------------------------------------------
    function trash(photos) {
        if (refused(photos)) return
        change(["trash"], paths(photos), true,
               got => told(got, n => Words.photos(n) + " moved to Trash", () => putBack(got.done.map(d => d[1]), true)))
    }
    function putBack(files, undoing) {
        change(["restore"], files, inTrash, got => told(got, n => Words.photos(n) + " back where " + (n === 1 ? "it was" : "they were"),
               undoing ? null : () => trashAgain(got.done.map(d => d[1]))))
    }
    function trashAgain(files) { change(["trash"], files, !inTrash, got => told(got, n => Words.photos(n) + " back in Trash", null)) }
    function restore(photos) { putBack(paths(photos), false) }

    // d: to the Trash; from there for good, asked first
    function remove() { const t = targets(); if (inTrash) askDelete(t, false); else trash(t) }
    function askDelete(photos, all) {
        if (!photos.length) return
        confirm.ask(all ? "Empty Trash?" : photos.length === 1 ? "Delete this photo for good?" : "Delete " + Words.photos(photos.length) + " for good?",
                    (all ? Words.photos(photos.length) + " will be deleted for good. " : "") + "This can’t be undone.", all ? "Empty" : "Delete",
                    () => change(["delete"], paths(photos), true, got => told(got, n => Words.photos(n) + " deleted for good", null)))
    }
    // The view's Empty: Screenshots' go to the Trash, the Trash's for good
    readonly property bool canEmpty: (inTrash || store.view === "Screenshots") && store.ready && grid.count > 0
    function empty() {
        if (!canEmpty || viewer.open) return
        if (inTrash) askDelete(grid.photos, true); else trash(grid.photos)
    }

    // From the sidebar's menu: the view opens first, and only what it then shows goes
    property string emptying: "\u0000"
    signal viewAsked(string view)
    function emptyView(view) { emptying = view; viewAsked(view); store.read() }
    Connections {
        target: root.store
        function onUpToDate(view) { const mine = view === root.emptying; root.emptying = "\u0000"; if (mine) root.empty() }
    }

    // Whether a view takes these photos: not the folder they are all in, and Screenshots none
    function takes(view, photos) {
        if (!photos.length || inTrash || view === "Screenshots") return false
        if (view === store.trash) return !locked(photos)
        if (view === "Wallpapers") return photos.some(p => !(p.file + "/").startsWith("Wallpapers/"))
        if (locked(photos)) return false
        return photos.some(p => Words.folder(p.file) !== view)
    }
    function put(photos, view) {
        if (!takes(view, photos)) return
        if (view === store.trash) trash(photos)
        else if (view === "Wallpapers") wallpaper(photos)
        else move(photos, view, false)
    }
    function move(photos, folder, isNew) {
        const view = store.view, f = store.folders.find(k => k.folder === folder)
        const leaves = view === "" ? !!f && f.hidden : folder !== view && !folder.startsWith(view + "/")
        change(["move", "--to=" + folder].concat(isNew ? ["--new"] : []), paths(photos), leaves,
               got => told(got, n => Words.photos(n) + " moved to " + folderName(got.folder), () => moveBack(got.done)))
    }
    function moveBack(pairs) {
        const both = []
        for (const [was, now] of pairs) both.push(now, was)
        change(["move", "--back"], both, false, got => told(got, n => Words.photos(n) + " moved back", null))
    }
    // A copy goes to Wallpapers: the photo stays on the timeline, and a HEIC is made one the desktop can show
    function wallpaper(photos) {
        change(["wallpaper"], paths(photos), false, got => {
            const made = (got.done || []).map(d => d[1])
            if (!got.error && !made.length && !got.failed.length) toast.show("Already in Wallpapers")
            else told(got, n => Words.photos(n) + " copied to Wallpapers", () => change(["trash"], made, store.view === "Wallpapers",
                      g => told(g, n => Words.photos(n) + " out of Wallpapers", null)))
        })
    }
    function askMove() { const t = targets(); if (t.length && !inTrash && !refused(t)) movePanel.ask(t, (folder, isNew) => folder === "Wallpapers" ? put(t, folder) : move(t, folder, isNew)) }

    // Folders ----------------------------------------------------------------------------------------------------------
    // inside: a folder to make it in, "" the library itself
    function askNewFolder(inside) {
        prompt.ask("New folder", "", name => { if (name) newFolder(inside ? inside + "/" + name : name) }, -1,
                   "In " + (inside || "your photos’ folder") + ", on the disk too")
    }
    function newFolder(folder) {
        run(["mkdir", "--window", "--", folder], null, got => {
            if (got.error) toast.show(got.error, { danger: true })
            else { folderMade(got.folder); toast.show("Folder " + got.folder + " made") }
        })
    }
    signal folderMade(string folder)
    function hide(folder, on, back) {
        run([on ? "hide" : "unhide", "--window", "--", folder], null, got => {
            if (got.error) { toast.show(got.error, { danger: true }); return }
            // Taken back, it is no change of its own: ⌘Z goes on to the one before
            if (!back) keep(() => hide(folder, !on, true))
            toast.show(folder + (on ? " is hidden, its photos off the timeline" : " is back on the timeline"), back ? {} : undoAction())
        })
    }

    // Elsewhere --------------------------------------------------------------------------------------------------------
    // path: in the library, "" itself. A photo is picked in its folder in Files
    function openInFiles(path) {
        Quickshell.execDetached([Quickshell.shellDir + "/../../files/bin/files", "show", store.library + (path ? "/" + path : "")])
    }
    // As Files copies: the files for an app that takes them, their paths for one that takes text
    function copy() {
        const all = targets(), t = all.filter(p => p.here)
        if (cloud.reads && t.length < all.length) { cloud.paths(all, paths => take(paths)); return }
        if (all.length && !t.length) toast.show("Only in the cloud: open it first, which gets it", { danger: true })
        take(t.map(p => store.library + "/" + p.file))
    }
    function take(paths) {
        if (!paths.length || copier.running) return
        copier.count = paths.length
        copier.text = paths.map(FilePath.wire).join("\0")
        copier.stdinEnabled = true
        copier.running = true
    }
    Process {
        id: copier
        property int count
        property string text
        command: ["python3", Quickshell.shellDir + "/../../files/lib/clipboard.py", "copy", "--paths-from", "-"]
        onStarted: { write(text); stdinEnabled = false }
        onExited: code => root.toast.show(code === 0 ? Words.photos(count) + " copied" : "The clipboard couldn’t be taken", { danger: code !== 0 })
    }
}
