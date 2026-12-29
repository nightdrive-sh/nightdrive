import QtQuick
import Quickshell
import "Format.js" as Format

// What the keys, the header's buttons and a drop ask of Files, over Ops (the changes) and Clip (the clipboard): each
// takes the marked files, or the picked one when none is marked (app.selection()), asks a name in the prompt when it
// needs one, and the confirm before what takes files away (the trash, deleting from it). changed() hears every result and
// picks what a change made, so a pasted or new file is the one picked after.
QtObject {
    id: root
    required property var app             // the window
    required property var prompt          // AppPrompt
    required property var confirm         // AppConfirm, its answered() wired to answered() here

    function copy(isCut) {
        if (app.trashShown) return
        if (app.inArchive) {                  // out of an archive: c now, p in a folder (Archive)
            if (isCut) app.archive.refuse()
            else app.archive.copy(app.marked.length ? app.marked : app.picked ? [app.picked] : [])
            return
        }
        app.clip.copy(app.selection(), isCut)
        if (isCut) app.marks = ({})
    }
    function paste() { if (!app.trashShown && !app.readOnly()) app.clip.paste(app.path) }
    // now: ⌘⌫ (Ctrl+Backspace), which moves them at once, as Finder does, unless the settings have it ask too; Undo (the
    // message's, ⌘Z) brings them back
    function trashPicked(now) {
        if (app.readOnly()) return
        const ps = app.selection()
        if (ps.length && !app.trashShown) trashPaths(ps, now)
    }
    // A single key asks first (d, Delete, a drop on Trash): a window that took the keyboard unnoticed while one typed a
    // message sent a file there with one d, lost once the trash was emptied (#3711). ⌘⌫ is a chord, pressed on purpose,
    // and asking each time made clearing Downloads a ⌘⌫ ⏎ for every file (#4087): it moves at once, and Undo is there.
    // That is the settings' "keys" (Except ⌘⌫); "always" asks for ⌘⌫ too, "never" for none of them (#6261).
    // The question names the files, a few and then how many more, so a stray d shows what it would take. Home's own
    // folders (Documents…), the sidebar's and home's hidden ones (.config…) get a line of their own and are always asked
    // about, whatever the setting: one d away, a running desktop's settings went. Home itself, the folders above it and the trash are
    // refused by lib/trash.py whatever asks.
    readonly property int namesShown: 3
    function kept(p) {
        const d = app.places.data
        const name = Format.base(p)
        const same = e => e.path.replace(/(.)\/+$/, "$1") === p      // a bookmark another program wrote may end in "/"
        return d.standard.indexOf(p) >= 0 || d.pinned.some(same) || d.bookmarks.some(same)
            || (Format.parent(p) === app.home && name.startsWith("."))
    }
    // “a”, “b” and “c”, or “a”, “b”, “c” and 4 more
    function names(ps) {
        const q = ps.slice(0, ps.length > namesShown + 1 ? namesShown : ps.length).map(p => "“" + Format.base(p) + "”")
        const more = ps.length - q.length
        if (more) return q.join(", ") + " and " + more + " more"
        return q.length === 1 ? q[0] : q.slice(0, -1).join(", ") + " and " + q[q.length - 1]
    }
    function trashPaths(ps, now) {
        const ask = ps.filter(kept)
        const when = app.settings.trashAsk
        // Another app's Open window comes up by itself and takes the keyboard, so a single key asks there with "never" too;
        // and with the places not read, nothing is known to be the sidebar's or home's own
        const asks = when === "always" || (!now && (when !== "never" || !!app.pickRequest)) || !app.places.known
        pending = () => { app.ops.trash(ps); app.marks = ({}) }   // a No keeps the marks
        if (!asks && !ask.length) { answered(true); return }
        confirm.question = ps.length === 1 ? "Move " + names(ps) + " to the trash?" : "Move " + ps.length + " items to the trash?"
        const which = ps.length === 1 ? "" : names(ps) + ". "
        const own = !ask.length ? "" : (ps.length === 1 ? "It is" : names(ask) + (ask.length === 1 ? " is" : " are"))
                  + " one of home's own folders or the sidebar's. "
        confirm.detail = which + own + "Undo or the trash puts " + (ps.length === 1 ? "it" : "them") + " back."
        confirm.action = "Move to Trash"
        confirm.visible = true
    }

    // r / F2: the name with its stem picked, so typing keeps ".pdf"
    function askRename() {
        const f = app.picked
        if (!f || app.trashShown || app.readOnly()) return
        const dot = f.dir ? -1 : f.name.lastIndexOf(".")
        prompt.ask("Rename", f.name, name => { if (name && name !== f.name) app.ops.rename(f.path, name) }, dot > 0 ? dot : -1)
    }
    // a: a file, or a folder when the name ends in "/"; ⌘⇧N and the header's button: a folder
    function askNew(isDir) {
        if (app.trashShown || app.readOnly()) return
        prompt.ask(isDir ? "New folder" : "New file (end with / for a folder)", isDir ? "New folder" : "", name => {
            if (!name) return
            const dir = isDir || name.endsWith("/")
            app.ops.create(app.path, dir ? name.replace(/\/+$/, "") : name, dir)
        })
    }
    // ⌘L: a folder by its path; ~ is home
    function askGo() {
        prompt.ask("Go to folder", app.tilde(app.path), p => {
            if (!p) return
            const full = p === "~" ? app.home : p.startsWith("~/") ? app.home + p.slice(1) : p
            app.go(full.length > 1 ? full.replace(/\/+$/, "") : full, "")
        })
    }

    // T: the desktop's terminal (Settings › Apps › Default apps) in the folder on show. In an archive, the folder it
    // is in: its inside isn't a folder a shell can cd to. The trash's files are kept elsewhere, so it has none.
    readonly property string terminal: app.home + "/.config/hypr/scripts/terminal"
    // at: a folder of its own (a part of the path, CrumbMenu), else the one on show
    function openTerminal(at) {
        if (!at && app.trashShown) { app.say("The trash has no folder to open a terminal in", true); return }
        const dir = at || (app.inArchive ? Format.parent(app.archive.file) : app.path)
        // Through unwire.py: a folder named in Latin-1 keeps the byte Qt drops from argv (#4900)
        Quickshell.execDetached(["python3", "-I", Quickshell.shellDir + "/kit/unwire.py"].concat([terminal, "--dir", dir].map(Format.wire)))
    }

    // b: the picked folder among the bookmarks, or out of them; with a file picked, the folder on show. at: a folder of
    // its own (a part of the path, CrumbMenu)
    function toggleBookmark(at) {
        if (!at && (app.trashShown || app.readOnly())) return
        const p = at || (app.picked && app.picked.dir ? app.picked.path : app.path)
        const on = !app.places.bookmarked(p)
        app.ops.run([on ? "bookmark" : "unbookmark", p], (d, why) => {
            app.say(d ? (on ? "Bookmarked " : "Bookmark removed: ") + Format.base(p) : why, !d)
            app.manager.placesChanged()
        })
    }
    // The sidebar's ✕ on one of its folders: out of its group, with Undo putting it back where it was
    function removePlace(entry) {
        const own = entry.kind === "place"
        const group = own ? app.places.pinnedRows : app.places.bookmarkRows
        const next = group[group.findIndex(e => e.path === entry.path) + 1]
        app.ops.run([own ? "unpin" : "unbookmark", entry.path], (d, why) => {
            app.manager.placesChanged()
            if (!d) { app.say(why, true); return }
            app.offer("Removed " + entry.name, () => movePlace(entry.path, own ? "places" : "bookmarks", next ? next.path : ""))
        })
    }
    // A sidebar folder dragged to another place: to group ("places" or "bookmarks"), before another of it or at its end
    function movePlace(path, group, before) {
        app.ops.run(["place-move", path, "--to", group, "--before", before], (d, why) => {
            if (!d) app.say(why, true)
            app.manager.placesChanged()
        })
    }
    // Folders dragged into the sidebar from the list or another app: kept there, and as they are on the disk. Undo puts the
    // sidebar back as it was, one it had already to its old place
    function keepPlaces(paths, group, before) {
        app.ops.run(["place-move"].concat(paths, ["--to", group, "--before", before]), (d, why) => {
            app.manager.placesChanged()
            if (!d) { app.say(why, true); return }
            if (!d.undo) return               // they were there already
            const what = app.ops.count(paths.length, Format.base(paths[0]))
            app.offer(d.added.length === 0 ? "Moved " + what + " in the sidebar"
                      : group === "bookmarks" ? "Bookmarked " + what : "Added " + what + " to the sidebar",
                      () => app.ops.run(d.undo, (u, no) => { if (!u) app.say(no, true); app.manager.placesChanged() }))
        })
    }
    function unmount(entry) {
        app.ops.run(["unmount", entry.path], (d, why) => {
            app.say(d ? (d.said || entry.name + " can be taken out") : why, !d)   // a network drive says its own
            if (d && (app.path === entry.path || app.path.startsWith(entry.path + "/"))) app.go(app.home, "")
            app.places.refresh()
        })
    }
    function mount(entry, then) {
        app.say("Mounting " + entry.name + "…")
        app.ops.run(["mount", entry.device], (d, why) => {
            if (!d) { app.say(why, true); return }
            app.places.refresh()
            then(d.path)
        })
    }

    // The trash's: u puts back, d deletes for good after asking, ⌘⇧⌫ and Empty empty it after asking
    function restorePicked() {
        const ids = app.selectionIds()
        if (ids.length) { app.ops.restore(ids); app.marks = ({}) }
    }
    property var pending: null
    function askDelete() {
        const ids = app.selectionIds()
        if (!ids.length) return
        pending = () => app.ops.remove(ids)
        // The name is the row's ids come from: a marked one, not the picked one beside it (#4720)
        const row = app.marked.length ? app.marked[0] : app.picked
        confirm.question = ids.length === 1 ? "Delete “" + row.name + "” for good?" : "Delete " + ids.length + " items for good?"
        confirm.detail = "It can't be put back."
        confirm.action = "Delete"
        confirm.visible = true
    }
    function askEmpty() {
        pending = () => app.ops.empty()
        confirm.question = "Empty the trash?"
        confirm.detail = "Everything in it is deleted for good."
        confirm.action = "Empty"
        confirm.visible = true
    }
    function answered(ok) {
        confirm.visible = false
        const run = pending
        pending = null
        if (ok && run) run()
        app.toList()
    }

    // Files dropped on the list, a folder or a sidebar row: from Files moved, or copied with ⌥ held or onto another
    // disk, as in Finder (#5028; a window of Files' beside this one too); from another app copied; on the trash, trashed
    function dropped(e, into, toTrash) {
        // A folder's URL may end in "/" (another app's), and kept() wouldn't know Documents by it
        const ps = (e.urls || []).map(u => Format.path(u).replace(/(.)\/+$/, "$1")).filter(p => p)
        if (!ps.length) return
        if (app.archive.owner(into)) { app.archive.refuse(); return }
        e.accept(Qt.CopyAction)
        if (toTrash) { trashPaths(ps); return }
        if (ps.indexOf(into) >= 0) return
        const from = app.drag.from(e.source)
        if (from && !from.option) app.ops.drop(ps, into)
        else app.ops.copy(ps, into)
    }

    // A change's result: pick what it made here (a paste, a new name, an archive, what Undo put back), now if the
    // folder's rows have it already, else once they come; and read again what it may have moved
    function changed(d) {
        if (d) {
            const made = d.made || (d.moved || []).map(m => m[0]) || []
            const here = (d.restored || []).concat(made).find(p => Format.parent(p) === app.path)
            if (here) app.pick(here)
        }
        app.places.refresh()
        app.filesChanged()
        if (app.trashShown) app.loadTrash()
    }
}
