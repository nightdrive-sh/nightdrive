import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Notes, Nightdrive's window for the Markdown notes in ~/Notes: the folders and tags (NavSidebar), the notes in the one
// picked, newest first (NoteList), and the open one, written in where it is (NoteView, NoteEditor: Enter or a click
// puts the keyboard in its text, Esc takes it out). Apostrophe still opens one (⇧Enter), and Claude writes through the
// notes command (mcp.json). This file holds the window together: the narrow window's turns, the IPC, the changes to a
// note as a whole and quitting once what was written is saved. Claude beside the note (⌘J) is NotesClaude.qml's. The list's keys are NoteKeys.qml's, the marks Marks.qml's,
// what acts on several notes at once (move, trash, cut) Batch.qml's.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true }
        title: "Notes"
        implicitWidth: 900
        implicitHeight: 620
        color: c.bg
        visible: !quitting      // closed over a reload too, which makes the window anew, while the last saves run
        onClosed: win.quit(true)

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        Store { id: store }
        NoteSearch {
            id: search
            command: store.command
            onFoundChanged: store.found = found
            // The note shown is one it found: the first, unless the one shown already is
            onArrived: if (found.length && store.index < 0) win.pick(found[0].id)
        }
        // The notes changed (a save, Claude, another app): the search's answer may have too
        Connections { target: store; function onRawChanged() { if (search.active && store.raw) search.run() } }
        NoteActions { id: actions; command: store.command }
        Binding { target: store; property: "held"; value: actions.running }
        // A marked note dragged takes the other marked ones with it
        NoteDrag { id: drag; c: win.look; sidebar: nav
                   onDropped: (id, folder) => batch.move(marks.ids[id] ? batch.targets() : [id], folder) }
        KeyHelp { id: keyHelp }
        Marks { id: marks; store: store }
        Batch { id: batch; win: win; store: store; actions: actions; view: view; marks: marks; toast: toast }
        readonly property QtObject look: c

        // The list is read again every few seconds: Apostrophe, Files or a sync may add, rename or remove a note
        // meanwhile, and Quickshell has no folder watcher (the open note's own file is watched: Store.qml)
        Timer { interval: 5000; running: true; repeat: true; onTriggered: store.refresh() }

        // Narrow windows, as Mail's: below navMin the folders and tags hide (f or the list's button shows them), and
        // below onePaneMax the list and the note take turns, as in Garage: Esc on the note shows the list, a click or
        // Enter on a note the note; there f shows the folders in the list's place. ⌘B shows and hides the sidebars.
        readonly property int navMin: 960
        readonly property int onePaneMax: 620
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null            // ⌘B's, in a wide window
        property var navChoice: null                // f's, over what the width says
        property bool listOpen: false               // in one pane: the list shows instead of the note
        property bool navOpen: false                // in one pane, with the list open: the folders show instead of it
        readonly property bool sidebarShown: covered || crowded ? false
            : onePane ? listOpen && !navOpen : sidebarChoice !== null ? sidebarChoice : true
        readonly property bool navShown: covered || crowded ? false : onePane ? listOpen && navOpen
            : sidebarShown && (navChoice !== null ? navChoice : width >= (claudeShown ? claudeNavMin : navMin))

        // Claude beside the note (NotesClaude), as Home's beside its pages: with it the folders make way up to
        // claudeNavMin and the list up to claudeRoom, and in one pane so does the note
        property bool claudeShown: false
        readonly property int claudeNavMin: 1380
        readonly property int claudeRoom: 1000
        readonly property bool crowded: claudeShown && !onePane && width < claudeRoom
        readonly property bool covered: claudeShown && onePane
        function showClaude(on) {
            if (on) { view.release(); claudeShown = true; Qt.callLater(claude.focusForward) }
            else { claudeShown = false; view.forceActiveFocus() }
        }
        // What made way for Claude comes back in its place
        function roomForLists() { if (covered || crowded) showClaude(false) }
        // ⌘Z from Claude's empty field, or the list: its last change in the note
        function undoClaude(redo) {
            if (!view.undoOutside(redo)) toast.show(redo ? "Nothing to make again" : "No change of Claude's to take back here: ⌘Z in the note undoes yours")
        }
        // A note's link in Claude's reply: by its id (or the title, should it write that), wherever the list is now
        function openNote(who) {
            const want = who.toLowerCase()
            const n = store.notes.find(n => n.id === who) || store.notes.find(n => n.title.toLowerCase() === want || n.id.toLowerCase() === want + ".md")
            if (!n) return store.meant(who, id => id && store.notes.some(n => n.id === id) ? openNote(id)
                                       : toast.show("That note isn't here any more"))
            if (!store.shown.some(s => s.id === n.id)) {
                if (!view.leave()) return
                list.field.text = ""; search.query = ""
                store.picked = n.id
                store.pickFolder("")
            }
            if (covered) showClaude(false)
            pick(n.id)
        }
        onOnePaneChanged: { listOpen = false; navOpen = false }
        function toggleSidebar() { if (covered || crowded) { roomForLists(); if (!onePane) sidebarChoice = true } else if (onePane) { listOpen = !listOpen; navOpen = false } else sidebarChoice = !sidebarShown }
        // f: the folders and tags shown and the keys in them (NavSidebar's), or back to the notes; hidden again on the
        // way back only if f showed them
        property bool navForKeys: false
        function toFolders(framed) {
            if (nav.activeFocus) return fromFolders()
            if (framed) c.keyboard = true       // the picked row's frame shows where the keys went
            roomForLists()
            view.release()
            navForKeys = !navShown
            if (onePane) { listOpen = true; navOpen = true }
            else if (navForKeys) { sidebarChoice = true; navChoice = true }
            nav.forceActiveFocus()
        }
        function fromFolders() {
            if (onePane) navOpen = false
            else if (navForKeys) navChoice = null
            navForKeys = false
            view.forceActiveFocus()
        }
        // A note asked for from outside (`notes show`, `new`): a search, also one just put back, would pick its first note
        // over it once it has its answer
        function askedFor() { place.drop(); list.field.text = ""; search.query = "" }
        // Another note leaves the one shown, saved (not with a conflict to settle: NoteView.leave)
        function pick(id) { if (!view.leave()) return; store.picked = id; listOpen = false; navOpen = false; view.home() }

        // Search (/, ⌘F): the field in the sidebar, shown first if it was hidden; what was written saved first.
        // ⏎ or ↓ there goes to the notes found (the keys move in them), Esc ends the search: every note again.
        function find() {
            roomForLists()
            view.release()
            if (onePane) listOpen = true; else sidebarChoice = true
            list.field.forceActiveFocus()
        }
        function searchDone(clear) {
            if (clear) { list.field.text = ""; search.query = "" }
            if (onePane && !clear && store.note) listOpen = false
            view.forceActiveFocus()
        }

        // New (n, ⌘N, `notes new [TITLE]`): no question first. Without a title the note is "Untitled.md" with "# " in
        // it and the cursor after it, so its title is the first thing written, and its file is named after it once it
        // is left (refile). The note being written is left first, saved; one left empty on its own goes then
        // (NoteEditor).
        function newNote(title) {
            if (!view.leave()) return
            if (covered) showClaude(false)
            if (namePanel.visible) namePanel.answer(false)     // a rename being asked
            store.create(title.trim(), note => { win.listOpen = false; view.home(); view.editNew(note) }, win.failed)
        }

        // Rename (F2, r), Trash (Delete, ⌘⌫), refile, the folders and every Undo act on the files, so they wait for what was written to be saved:
        // the editor is left first (with a conflict unsettled, not at all), and whenSaved runs them in turn, each once
        // no save and no change before it is running
        property var queue: []
        function whenSaved(fn) { queue.push(fn); next() }
        function next() {
            if (view.busy || actions.running) return
            const fn = queue.shift()
            if (fn) { fn(); next() }
            else if (quitting && place.live) gone()
        }
        function failed(message) { toast.show(message, { danger: true }) }
        // A note left in the editor: its file named after its title now, if it was named after the one it had
        // (a new note's "Untitled.md" too). Shown under its new id if it is still the one shown. One gone meanwhile
        // (trashed elsewhere) says nothing: the editor has said where what was written went.
        property var refiles: []        // those not answered yet, { id, was }: asked again after a reload (NotesKeep)
        function refile(id, was) {
            const asked = { id: id, was: was }
            const answered = () => { refiles = refiles.filter(r => r !== asked) }
            refiles = refiles.concat([asked])
            whenSaved(() => actions.refile(id, was, r => {
                answered()
                if (!r.renamed) return
                place.renamed(r.old_id, r.id)
                if (store.picked === r.old_id) store.follow(r.id, r.old_id)
                else store.refresh()
            }, () => { answered(); store.refresh() }))
        }
        // Rename and Trash leave the editor without refile: the file is renamed or gone next anyway. The title is
        // written in where it is, in the note's header (#4094); the panel asks only while the list has the whole window.
        function renameNote() {
            if (!view.leave(false) || !store.note) return
            if (view.renameTitle()) return
            const id = store.note.id, title = store.note.title
            namePanel.ask("New title", title, t => { if (t && t !== title) win.renameTo(id, t) })
        }
        // The renamed note stays shown, under its new id, if it still is the one shown (another may have been picked
        // while its title was written in). What was written is saved first, under the name it had.
        function renameTo(id, title) {
            view.release()
            win.whenSaved(() => actions.rename(id, title, r => {
                if (store.picked === id) store.follow(r.id, id)
                else store.refresh()
                if (r.renamed) toast.show("Renamed to " + r.title, { action: "Undo", run: () => win.unrename(r) })
            }, win.failed))
        }
        // Move (m, a drag onto a folder, x then p) and Trash (d, Delete, ⌘⌫): Batch.qml, for the marked notes too
        // New folder (+ by the sidebar's title): in the folder picked, shown at once
        function newFolder() {
            const inside = store.scopeTag ? "" : store.scopeFolder
            namePanel.ask(inside ? "New folder in " + inside : "New folder", "", name => {
                if (name) win.makeFolder(inside ? inside + "/" + name : name)
            })
        }
        function makeFolder(path) {
            whenSaved(() => actions.mkdir(path, r => { store.pickFolder(r.path); store.raw = ""; store.refresh() }, win.failed))
        }
        // An empty one only (notes rmdir refuses the rest); Undo makes it again
        function removeFolder(path) {
            whenSaved(() => actions.rmdir(path, r => {
                store.pickFolder(path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "")
                store.raw = ""; store.refresh()
                toast.show("Removed the folder " + path, { action: "Undo", run: () => win.makeFolder(path) })
            }, win.failed))
        }
        // ⌘K's note: the keys are its list's then, not still in the search or Claude's field
        function goNote(id) { openNote(id); if (store.picked === id) view.forceActiveFocus() }
        // ⌘K's folder or tag (NoteJump): every note of it, whatever was searched for, the keys in the list
        function openPlace(place) {
            if (!view.leave()) return
            roomForLists()
            list.field.text = ""; search.query = ""
            if (place.tag !== undefined) store.pickTag(place.tag); else store.pickFolder(place.folder)
            if (onePane) { listOpen = true; navOpen = false }
            view.forceActiveFocus()
        }
        function pickTag(tag) { store.pickTag(tag); if (onePane) { listOpen = true; navOpen = false } }

        function unrename(r) { whenSaved(() => actions.unrename(r, back => store.follow(back.id, r.id), win.failed)) }

        // What was written is saved before Notes goes: the note left as Esc leaves it (saved, refiled, or gone if
        // a new one is empty), or with a conflict unsettled, its text kept aside (NoteEditor.flush); then what is
        // still running or waiting (next). flush(true) after leave too: a conflict its save runs into is then kept aside.
        // Closed right after a reload, it waits for what that left undone to be back (NotesKeep calls this again); a
        // reload while it closes goes on closing it (#5083).
        // own: the user closed it, and the next start opens on the folder alone (NotesKeep's place.close()); a restart
        // comes back to all of it (place.leave())
        property bool quitting: false
        function gone() { place.end(); Qt.quit() }
        function quit(own) {
            place.going(own)
            quitting = true
            if (!place.live) { place.closing(); return }
            view.leave(); view.flush(true); next()
        }
        Connections { target: view; function onBusyChanged() { win.next() } }
        Connections { target: actions; function onRunningChanged() { win.next() } }
        // A save that never answers (notes.py stuck): gone after a moment all the same; --md5 keeps a cut one out
        Timer { running: win.quitting; interval: 5000; onTriggered: win.gone() }

        IpcHandler {
            target: "notes"
            function refresh(): void { store.refresh() }
            function pick(id: string): void { win.askedFor(); win.pick(id); store.refresh() }
            // Claude shown or hidden, and a line to it as its field sends it (tests)
            function claude(shown: bool): void { win.showClaude(shown) }
            function ask(text: string): void { win.showClaude(true); claude.send(text) }
            function newNote(title: string): void { win.askedFor(); win.newNote(title) }
            // `notes find [WORDS]`: the search, its words given or to type
            function find(words: string): void { win.askedFor(); win.find(); list.field.text = words; search.query = words }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }      // the pointer hides the keys' frame
            NoteKeys {
                id: keys
                c: win.look; sheet: sheet; view: list.view
                goTo: view.editing ? null : noteJump        // while writing ⌘K is the text's link
                win: win; store: store; note: view; nav: nav; noteMarks: marks; batch: batch
                finder: search; claude: claude; toast: toast; movePanel: movePanel
            }

            NavSidebar {
                id: nav
                visible: win.navShown
                Layout.preferredWidth: win.onePane ? -1 : win.width < 1100 ? 180 : 210
                Layout.fillWidth: win.onePane
                z: 1                        // a folder's tip lies over the list
                c: win.look
                store: store
                active: activeFocus
                claude: claude.can || freeFolders.paths.length ? freeFolders : null
                onFolderMenu: (row, at, path) => folderMenu.openAt(row, at, path)
                onNewFolder: win.newFolder()
                onRemoveFolder: path => win.removeFolder(path)
                onChosen: if (win.onePane) win.navOpen = false
            }
            NoteList {
                id: list
                visible: win.sidebarShown
                showNew: win.onePane
                navShown: win.navShown
                drag: drag
                onShowNav: win.toFolders()
                onNewNote: win.newNote("")
                claudeButton: win.onePane && claude.can
                onClaudeAsked: win.showClaude(true)
                Layout.preferredWidth: win.onePane ? -1 : win.navShown && win.width < 1100 ? 250 : 280
                Layout.fillWidth: win.onePane
                c: win.look
                store: store
                search: search
                marks: marks
                cutSet: batch.cutSet
                onSearchDone: clear => win.searchDone(clear)
                active: view.activeFocus
                onPicked: id => win.pick(id)
            }
            // While the list shows in one pane the note is there at no width: it keeps the keyboard, so the arrows still
            // move between the notes, as in Garage
            NoteView {
                id: view
                Layout.preferredWidth: win.onePane && win.listOpen || win.covered ? 0 : -1
                Layout.fillWidth: !(win.onePane && win.listOpen || win.covered)
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                onePane: win.onePane
                marks: search.words
                focus: true
                claudeButton: claude.can && !win.claudeShown
                claudeAsks: claude.ask !== null
                onClaudeAsked: win.showClaude(true)
                onBack: if (view.leave()) { win.listOpen = true; win.navOpen = false }
                onNewNote: win.newNote("")
                onRename: win.renameNote()
                onRenamed: (id, title) => win.renameTo(id, title)
                onTrash: if (store.note) batch.trash([store.note.id])     // its header's button: that note alone
                onWroteIn: (id, was) => win.refile(id, was)
                onTagPicked: tag => win.pickTag(tag)
                onMessage: (text, danger) => toast.show(text, { danger: danger })
            }
            // A card with room around it, as Home's
            NotesClaude {
                id: claude
                visible: win.claudeShown && can
                Layout.fillWidth: win.onePane
                Layout.preferredWidth: win.onePane ? -1 : Math.round(Math.min(460, (win.width - (nav.visible ? nav.width : 0) - (list.visible ? list.width : 0)) * 0.48))
                Layout.fillHeight: true
                Layout.topMargin: 14; Layout.bottomMargin: 14; Layout.rightMargin: 14; Layout.leftMargin: win.onePane ? 14 : 0
                c: win.look
                store: store
                view: view
                toast: toast
                // What is written in the note is saved first: Claude reads the file
                ahead: go => { view.flush(false); win.whenSaved(go) }
                onHide: win.showClaude(false)
                onLeave: view.forceActiveFocus()
                onUndoAsked: back => win.undoClaude(!back)
                onOpenNote: id => win.openNote(id)
                // Asked while it is hidden: said once, and the note's button says it until it is answered
                onAskChanged: if (ask && !win.claudeShown) toast.show("Claude asks you something", { action: "Answer", run: () => win.showClaude(true), duration: 8000 })
            }
        }

        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            onClosed: if (!view.editing) view.forceActiveFocus()
        }

        MovePanel {
            id: movePanel
            behind: content
            c: win.look
            store: store
            cardWidth: Math.min(440, win.width - 32)
            onClosed: if (!view.editing) view.forceActiveFocus()
        }

        // Which folders Claude uses without asking, and the sidebar's menu that says and sets it (#6069)
        ClaudeFolders { id: freeFolders; onFailed: why => toast.show(why, { danger: true }) }
        Connections { target: store; function onFoldersChanged() { freeFolders.refresh() } }    // one may have been renamed
        FolderMenu {
            id: folderMenu
            c: win.look
            claude: freeFolders
            behind: content
            onMessage: text => toast.show(text)
            onClosed: if (!view.editing) view.forceActiveFocus()
        }

        NoteJump { id: noteJump; c: win.look; win: win; store: store }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
        // Two fingers to the right, and the mouse's back button: as the arrow in the header (#6210)
        AppMouseNav { enabled: content.enabled; canBack: win.onePane && !win.listOpen && !win.covered; onBack: if (canBack) if (view.leave()) { win.listOpen = true; win.navOpen = false } }
    }
    // Where the window is over a restart or a crash (#5905), and what is being written over a reload on save (#4178)
    NotesKeep { id: place; win: win; store: store; view: view; list: list; nav: nav; search: search }

    // What is written to Claude and not sent, on disk until it is (#5048)
    AppDraft {
        name: "notes"
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        leave: () => win.quit(false)
        onFailed: why => toast.show(why, { danger: true })
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
