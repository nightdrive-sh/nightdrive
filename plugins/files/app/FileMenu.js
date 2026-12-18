.pragma library
.import "Format.js" as Format
.import "kit/Printable.js" as Printable

// Which rows Files' right-click menu (FileMenu.qml, #4324) offers, told by what was clicked and where the window is:
// only the rows that apply, each with the key that does the same (FileKeys), so the menu teaches the keys. The ids are
// what FileMenu.qml runs, through the same functions as those keys.
//   files(rows, at) → the rows for files and folders (rows: the ones the menu acts on, { name, dir }, never empty)
//   space(at)       → the rows for the free space (under the rows, the grid's gaps, an empty folder)
// at: { trash, archive, searching, picker, clipFiles, bookmarked, backup, sortBy, reversed, hidden, empty }: the trash on show,
// inside an archive, a search's results, another app's Open or Save window, files on the clipboard, the one folder
// clicked is a bookmark, backup set up (Previous Versions), the order, hidden files shown, the folder (or the trash) has no rows.

function row(id, text, glyph, keys) { return { id: id, text: text, glyph: glyph, keys: keys || "" } }
// A thin line above the row (AppMenu's line) where the rows change kind: opening, then changing or sending, then looking
// into it, then the trash apart (the kit's rule, #5139)
function lined(r) { r.line = true; return r }

function files(rows, at) {
    // Another app's Open or Save window changes nothing but a new folder to save in
    if (at.picker) return [row("newFolder", "New Folder", "folder-plus", "⌘⇧N")]
    if (at.trash) return [
        row("restore", "Put Back", "undo-2", "u"),
        lined(row("delete", rows.length > 1 ? "Delete " + rows.length + " Items for Good" : "Delete for Good", "x", "d"))
    ]
    const one = rows.length === 1 ? rows[0] : null
    // An archive's inside is read-only and not on disk: look at a file, copy it out (c, then p in a folder)
    if (at.archive) return (one && !one.dir ? [row("quickLook", "Quick Look", "eye", "Space")] : [])
        .concat(one && one.dir ? [row("open", "Open", "folder-open", "⏎")] : [], [row("copy", "Copy", "copy", "c")])

    const archive = !!one && !one.dir && Format.isArchive(one.name)
    const anyFile = rows.some(r => !r.dir)
    const out = []
    // ⏎ extracts an archive (openRow): Open is ⌘O there, its app's, and Extract and Look Inside stand beside it
    if (archive) out.push(row("openApp", "Open", "app-window", "⌘O"), row("extract", "Extract", "package-open", "e"),
                          row("look", "Look Inside", "folder-search", "l"))
    // ⏎ opens the picked one alone: with several marked, Open With… opens them all
    else if (one) out.push(row("open", "Open", one.dir ? "folder-open" : "app-window", "⏎"))
    out.push(row("openWith", "Open With…", "external-link", "⇧O"))
    if (one) out.push(row("quickLook", "Quick Look", "eye", "Space"))
    out.push(lined(row("copy", "Copy", "copy", "c")), row("cut", "Cut", "scissors", "x"))
    if (one && one.dir && at.clipFiles) out.push(row("pasteInto", "Paste Into Folder", "clipboard-paste", ""))
    if (one) out.push(row("rename", "Rename…", "pencil", "r"))
    out.push(row("compress", "Compress…", "archive", "z"))
    if (anyFile) out.push(row("mail", "Mail", "mail", "m"))
    if (Printable.split(rows, true).ok.length) out.push(row("print", "Print…", "printer", "⌘P"))
    if (one && one.dir) out.push(at.bookmarked ? row("bookmark", "Remove Bookmark", "bookmark-minus", "b")
                                               : row("bookmark", "Bookmark", "bookmark", "b"))
    out.push(row("copyPath", rows.length > 1 ? "Copy Paths" : "Copy Path", "clipboard-copy", ""))
    if (one && at.backup) out.push(lined(row("versions", "Previous Versions…", "history", "⇧V")))
    if (one) out.push(at.backup ? row("info", "Get Info", "info", "⌘I") : lined(row("info", "Get Info", "info", "⌘I")))
    out.push(lined(row("trash", "Move to Trash", "trash-2", "d")))
    return out
}

const SORTS = [["name", "Name", "arrow-down-a-z"], ["modified", "Time", "clock"], ["size", "Size", "weight"], ["type", "Type", "file-type"]]

function space(at) {
    if (at.picker) return [row("newFolder", "New Folder", "folder-plus", "⌘⇧N")]
    if (at.trash) return at.empty ? [] : [row("empty", "Empty Trash", "trash-2", "⌘⇧⌫")]
    const out = []
    // A search's results are from many folders, and an archive's inside is read-only: nothing is made or pasted there
    if (!at.archive && !at.searching) {
        out.push(row("newFile", "New File", "file-plus", "n"), row("newFolder", "New Folder", "folder-plus", "⌘⇧N"))
        if (at.clipFiles) out.push(row("paste", "Paste", "clipboard-paste", "v"))
    }
    // The folder's own: a deleted file is found in what it had before
    // What is made in it, then a line and the folder's own (its versions, a terminal in it)
    const own = out.length
    if (at.backup && !at.archive && !at.searching) out.push(row("folderVersions", "Previous Versions…", "history", ""))
    out.push(row("terminal", "Open Terminal Here", "square-terminal", "⇧T"))
    if (own > 0) out[own].line = true
    // The order: the one on show has its arrow as the list's title has, and picked again turns it round (sortOn)
    for (const s of SORTS) {
        const r = row("sort:" + s[0], s[1], s[2], "")
        r.section = "Sort by"
        if (at.sortBy === s[0]) r.detail = at.reversed ? "↓" : "↑"
        out.push(r)
    }
    // A setting's row: it names the setting and its switch shows how it stands (AppMenu's checked)
    const h = row("hidden", "Hidden Files", "eye-off", "")
    h.section = "View"
    h.checked = !!at.hidden
    out.push(h)
    return out
}
