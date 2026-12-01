import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Story, Nightdrive's writing app for stories in ~/Documents/Stories: the story's files in a tree on the left
// (TreeSidebar), the one picked written in the middle (StoryEditor, Notes' Markdown editing from the kit), and room on
// the right for the story's Claude (#4117). This file holds the window together: the tree's keys (their sheet:
// KeyHelp.qml), the changes to the tree through story.py (Actions), the IPC, and quitting once what was written is saved.
ShellRoot {
    FloatingWindow {
        id: win
        title: "Story"
        implicitWidth: 1200
        implicitHeight: 760
        color: c.bg
        onClosed: win.quit()

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Store { id: store }
        Actions { id: actions; store: store }
        KeyHelp { id: keyHelp }

        // Files made, renamed or removed elsewhere (Files, Claude) show within a few seconds: no folder watcher
        Timer { interval: 5000; running: true; repeat: true; onTriggered: store.refresh() }

        property bool sidebarShown: true            // ⌘\ hides the tree for writing alone
        function failed(message) { toast.show(message, { danger: true }) }

        // A change to the tree waits for what was written to be saved: a rename or move of the open file would leave a
        // save running behind it with the old name. whenSaved runs them in turn, each once nothing is saving or running.
        property var queue: []
        function whenSaved(fn) { editor.flush(); queue.push(fn); next() }
        function next() {
            if (editor.busy || actions.running) return
            const fn = queue.shift()
            if (fn) { fn(); next() }
            else if (quitting) Qt.quit()
        }
        Connections { target: editor; function onBusyChanged() { win.next() } }
        Connections { target: actions; function onRunningChanged() { win.next() } }

        // The tree's keyboard, and back to the text
        function toTree() { tree.forceActiveFocus() }
        function write() { if (store.file) editor.focusText() }

        // New file (n: after the row picked; ⇧N: under it), its title asked first
        function newFile(under) {
            if (!store.project) return newStory()
            const row = store.row
            const parent = under && row ? row.id : ""
            const after = !under && row && row.kind === "file" ? row.id : ""
            // A folder picked: the new file goes into it
            const into = !under && row && row.kind === "folder" ? row.id : parent
            namePanel.ask(into ? "New file under " + store.rows.find(r => r.id === into).title : "New file", "", title => {
                if (title) win.whenSaved(() => actions.create(title, into, into ? "" : after, r => {
                    editor.focusNext = true             // written in at once, under its heading
                    editor.carry = 1000000000          // at its end, below the heading
                    store.follow(r.id)
                }, win.failed))
            })
        }
        // A rename or move answered: the row followed under its id, the cursor kept only when the open file comes back
        // under a new one (StoryEditor.carry)
        function moved(r) {
            if (r.id === r.old_id) editor.carry = -1
            store.follow(r.id)
        }
        function rename() {
            const row = store.row
            if (!row) return
            namePanel.ask("Rename", row.title, title => {
                if (!title || title === row.title) return
                if (row.id === store.picked && store.file) editor.keepPlace()
                win.whenSaved(() => actions.rename(row.id, title, win.moved, win.failed))
            })
        }
        // up, down, in (under the one above), out (after its parent): its file follows a folder it goes into or out of
        function move(how) {
            const row = store.row
            if (!row) return
            if (store.file) editor.keepPlace()
            win.whenSaved(() => actions.move(row.id, how, win.moved, win.failed))
        }
        // No question first: the trash keeps it, and the toast's Undo (⌘Z in the tree) puts it back in its place
        function trash() {
            const row = store.row
            if (!row) return
            const i = store.index
            win.whenSaved(() => actions.trash(row.id, r => {
                // The row below it picked, else the one above
                const rest = store.rows.filter(x => x.id !== row.id)
                store.follow(rest.length ? rest[Math.min(i, rest.length - 1)].id : "")
                toast.show("Moved " + r.title + " to the trash", { action: "Undo", run: () =>
                    actions.restore(r, back => store.follow(back.id), win.failed) })
            }, win.failed))
        }

        // The stories: switch, or make a new one with its Overview.md and Characters/
        function storyMenu(anchor) {
            const items = store.projects.map(p => ({ text: p.name, glyph: p.name === store.project ? "book-open-text" : "book",
                detail: p.name === store.project ? "open" : p.files + (p.files === 1 ? " file" : " files"), name: p.name }))
            menu.kind = "story"
            menu.search = items.length > 6
            menu.open(anchor || tree, items.concat([{ text: "New story…", glyph: "plus", action: "new" }]))
        }
        function newStory() {
            namePanel.ask("New story", "", name => {
                if (name) actions.newProject(name, r => {
                    win.openStory(r.name)
                    toast.show("Made " + r.name + ": its Overview.md says what it is, Characters/ holds who is in it")
                }, win.failed)
            }, -1, "Its folder in ~/Documents/Stories, with an overview and a folder for the characters")
        }
        function openStory(name) {
            editor.flush()
            win.whenSaved(() => { store.open(name); store.refresh() })
        }
        function rowMenu(anchor, row) {
            const file = row.kind === "file"
            menu.kind = "row"
            menu.search = false
            menu.open(anchor, (file ? [{ text: "Write in it", glyph: "pencil", detail: "⏎", act: "write" }] : []).concat([
                { text: "New file under it", glyph: "file-plus", detail: "⇧N", act: "under" },
                { text: "Rename", glyph: "text-cursor-input", detail: "r", act: "rename" },
                { text: "Move up", glyph: "arrow-up", detail: "⌥↑", act: "up" },
                { text: "Move down", glyph: "arrow-down", detail: "⌥↓", act: "down" },
                { text: "Move under the one above", glyph: "indent-increase", detail: "⌥→", act: "in" },
                { text: "Move out from under", glyph: "indent-decrease", detail: "⌥←", act: "out" },
                { text: "Move to the trash", glyph: "trash-2", detail: "Del", act: "trash" }]))
        }

        // What was written is saved before Story goes, then what is still running or waiting (next)
        property bool quitting: false
        function quit() { quitting = true; editor.flush(true); next() }
        // A save that never answers (story.py stuck): gone after a moment all the same; --md5 keeps a cut one out
        Timer { running: win.quitting; interval: 5000; onTriggered: Qt.quit() }

        IpcHandler {
            target: "story"
            function refresh(): void { store.refresh() }
            // `story show NAME`: that story open
            function pick(name: string): void { store.refresh(); win.openStory(name) }
        }

        Shortcut { sequence: "Ctrl+Q"; onActivated: win.quit() }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; enabled: !namePanel.visible; onActivated: win.newFile(false) }
        Shortcut { sequences: ["Ctrl+Shift+N", "Meta+Shift+N"]; enabled: !namePanel.visible; onActivated: win.newFile(true) }
        Shortcut { sequence: "F2"; enabled: !namePanel.visible; onActivated: win.rename() }
        Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: !namePanel.visible; onActivated: win.storyMenu(null) }
        Shortcut { sequences: ["Ctrl+\\", "Meta+\\"]; onActivated: win.sidebarShown = !win.sidebarShown }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            TreeSidebar {
                id: tree
                visible: win.sidebarShown
                Layout.preferredWidth: win.width < 1000 ? 210 : 250
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onOpened: id => win.write()
                onStoryMenu: anchor => win.storyMenu(anchor)
                onRowMenu: (anchor, row) => win.rowMenu(anchor, row)
                onNewFile: win.newFile(false)

                Keys.onPressed: e => {
                    const k = e.key, shift = e.modifiers & Qt.ShiftModifier
                    const alt = e.modifiers & Qt.AltModifier
                    const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                    win.look.moved(e)
                    sheet.pressed(e)
                    if (e.accepted) return
                    if (alt && k === Qt.Key_Up) win.move("up")
                    else if (alt && k === Qt.Key_Down) win.move("down")
                    else if ((alt && k === Qt.Key_Right) || k === Qt.Key_Tab) win.move("in")
                    else if ((alt && k === Qt.Key_Left) || k === Qt.Key_Backtab) win.move("out")
                    else if (k === Qt.Key_Down || k === Qt.Key_J) store.step(1)
                    else if (k === Qt.Key_Up || k === Qt.Key_K) store.step(-1)
                    else if (k === Qt.Key_Home) store.step(-store.rows.length)
                    else if (k === Qt.Key_End) store.step(store.rows.length)
                    else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || e.text === "e") win.write()
                    else if (e.text === "N" || e.text === "a") win.newFile(true)
                    else if (e.text === "n") win.newFile(false)
                    else if (e.text === "r") win.rename()
                    else if (e.text === "s") win.storyMenu(null)
                    else if (k === Qt.Key_Delete || (k === Qt.Key_Backspace && ctrl)) win.trash()
                    else if (k === Qt.Key_Z && ctrl && toast.act()) {}
                    else if (k === Qt.Key_Escape) win.write()
                    else return
                    e.accepted = true
                }
            }

            StoryEditor {
                id: editor
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                onDone: win.toTree()
                onMessage: (text, danger) => toast.show(text, { danger: danger })
            }
            // The story's Claude goes here, on the right (#4117)
        }

        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            okLabel: "OK"
            onClosed: if (!editor.writing) win.toTree()
        }

        AppMenu {
            id: menu
            property string kind: ""
            c: win.look
            onPicked: item => {
                if (kind === "story") {
                    if (item.action === "new") win.newStory()
                    else win.openStory(item.name)
                    return
                }
                if (item.act === "write") win.write()
                else if (item.act === "under") win.newFile(true)
                else if (item.act === "rename") win.rename()
                else if (item.act === "trash") win.trash()
                else win.move(item.act)
            }
        }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }

        Component.onCompleted: tree.forceActiveFocus()
    }
}
