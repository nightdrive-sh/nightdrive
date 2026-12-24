import QtQuick
import qs.kit

// Notes' keys: the shared ones from the kit's AppKeys (#5689), here only what they do, and Notes' own (their sheet:
// KeyHelp.qml). Two places have them: the folders and tags (NavSidebar), and the list, whose keys the note's view holds
// while the keyboard isn't in its text (NoteView: j k go on in the notes at any width). In a text (the note's, its title, the search,
// Claude's field) they are the text's own, but for F2 and the ⌘ keys that work from anywhere. d m x act on the marked
// notes (Marks.qml) or the picked one, and p moves what x cut here (Batch.qml).
AppKeys {
    id: root
    required property var win               // the window: find(), newNote(), toFolders() …
    required property QtObject store
    required property NoteView note         // the open note; the kit's `view` is the list's rows
    required property NavSidebar nav
    required property QtObject noteMarks
    required property QtObject batch
    required property QtObject finder       // NoteSearch
    required property NotesClaude claude
    required property QtObject toast
    required property QtObject movePanel

    // Where the keys are: "" in a text and in Claude's pane, whose keys aren't the list's
    readonly property string here: nav.activeFocus ? "nav" : note.activeFocus ? "list" : ""
    // One pane, the list in the note's place
    readonly property bool listAlone: win.onePane && win.listOpen

    // Another note shown: the one in the editor is left first, saved (not with a conflict to settle). In one pane the
    // list stays (win.pick shows the note in its place)
    function to(i) {
        if (!store.shown[i] || !note.leave()) return
        const n = store.shown[Math.min(i, store.shown.length - 1)]      // a new one left empty is out of the list now
        if (n) store.picked = n.id
        note.home()
    }
    function page(d) { note.scroll(d * (note.height - 120)) }
    // Esc: Claude over the note, the marks, a cut, the note (one pane) and the search, the first of them there is
    function letGo() {
        if (win.covered) win.showClaude(false)
        else if (noteMarks.count) noteMarks.clear()
        else if (batch.uncut()) return
        else if (win.onePane && !win.listOpen && store.notes.length) win.listOpen = true
        else if (finder.active) win.searchDone(true)
    }

    app: "notes"
    list: note
    inSidebar: here === "nav"               // no `sidebar`: the window's own turns show and hide it (toFolders)
    sheetTakes: false                       // with the sheet up a key does its own thing too
    navCount: here ? nav.entries.length : 0
    navIndex: nav.current
    onNavPicked: i => nav.pick(nav.entries[i])
    count: here === "list" ? store.shown.length : 0
    index: store.index
    onPicked: i => to(i)
    enter: () => {}                         // no note picked: s marks none
    marking: ({ count: noteMarks.count, rows: () => noteMarks.notes, toggle: i => noteMarks.toggleAt(i),
                set: (i, on) => noteMarks.set(store.shown[i], on), all: () => noteMarks.all(), clear: () => noteMarks.clear() })

    // One pane, Claude's: the note and the list are out of sight, so no key may reach them (d would trash)
    takes: t => t === "F2" || (here === "list" && win.covered ? ["Esc", "⏎", "⇧⏎"].indexOf(t) >= 0 : here !== "")
    // These act on the list, so only from it, and not in Claude's pane: no Shortcuts, which work from anywhere. While
    // writing ⌘B is bold (the kit's MarkdownHelp.qml)
    asKeys: ["select", "delete", "cut", "paste", "undo"].concat(note.editing ? ["sidebar"] : [])
    overPanel: ["sidebar"]
    inFields: ["F2"]
    ownRepeats: ["s", "⇧J", "⇧K", "⌘Z", "⌘⇧Z"]

    readonly property var anyplace: ({
        "new": () => win.newNote(""),
        newFolder: () => win.newFolder(),
        search: () => win.find(),
        sidebar: () => win.toggleSidebar(),
        claude: () => claude.turn(win.claudeShown, on => win.showClaude(on)),
        rename: () => win.renameNote(),
        // What the toast offers, else Claude's last change in the note shown (#5131)
        undo: () => { if (!toast.act()) note.undoOutside(false) },
        quit: () => win.quit(true)
    })
    readonly property var listDoes: ({
        // Left before the step is counted: a new note left empty goes then, and the rows with it
        move: () => note.leave() ? pass : undefined,
        // One pane: → too shows the note, from the list; with Claude over them ⏎ goes to its field
        open: (row, i, t) => {
            if (win.covered) claude.focusForward()
            else if (listAlone) win.listOpen = false
            else if (t !== "→") note.edit()
        },
        back: () => win.toFolders(true), panes: () => win.toFolders(true),
        // One pane with the note alone: marked there out of sight, ⌘A and d trashed every note. The list shows first
        select: t => {
            if (win.onePane && store.notes.length) win.listOpen = true
            if (t === "⌘a" || !note.noteEditor.blankNew) return pass
            // A new note left empty goes as it is left: nothing to mark, only the one come to
            act("move", t === "⇧↑" ? "↑" : "↓")
            if (t !== "s" && index >= 0) marking.set(index, true)
        },
        "delete": () => batch.trash(batch.targets()),
        cut: () => batch.cutNotes(),
        paste: () => batch.paste(),
        close: () => letGo()
    })
    does: Object.assign({}, anyplace, here === "list" ? listDoes : {})
    navDoes: ({
        open: () => win.fromFolders(), back: () => win.fromFolders(), panes: () => win.fromFolders(), close: () => win.fromFolders(),
        sidebar: () => win.toggleSidebar(),
        quit: () => win.quit(true),             // the kit's own would leave what is being saved
        "delete": () => { if (store.scopeFolder && !store.scopeTag) win.removeFolder(store.scopeFolder) }
    })

    readonly property var redo: ({ "⌘⇧Z": () => note.undoOutside(true) })
    own: here !== "list" ? ({}) : Object.assign({
        e: () => note.edit(),
        f: () => win.toFolders(),
        m: () => batch.askMove(movePanel),
        "⇧⏎": () => { if (win.covered || listAlone) act("open", "⏎"); else store.edit() },
        "⇧J": () => act("select", "⇧↓"), "⇧K": () => act("select", "⇧↑"),
        Space: () => page(1), "⇧Space": () => page(-1), PgDn: () => page(1), PgUp: () => page(-1)
    }, redo)
    navOwn: Object.assign({
        f: () => win.fromFolders(), "⇧⏎": () => win.fromFolders(),
        "⇧J": () => act("move", "↓"), "⇧K": () => act("move", "↑")
    }, redo)
}
