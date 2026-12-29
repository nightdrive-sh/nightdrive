import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Drafts.js" as Drafts

// Story, Nightdrive's writing app for stories in ~/Documents/Stories: the story's groups and files in a tree on the
// left (TreeSidebar: chapters, days, their files), the one picked written in the middle (StoryEditor, Notes' Markdown
// editing from the kit), and the story's own Claude on the right (StoryClaude, #4117: the kit's ClaudeThread). This
// file holds the window together: the tree's keys (the kit's AppKeys; their sheet: KeyHelp.qml), the changes to the tree
// through story.py (Actions), the IPC, and quitting once what was written is saved. In a narrow window the three take turns: Panes.qml.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true }
        title: "Story"
        implicitWidth: 1440
        implicitHeight: 760
        color: c.bg
        visible: !quitting      // closed over a reload too, which makes the window anew, while the last saves run
        onClosed: win.quit()

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Store { id: store }
        Actions { id: actions; store: store }
        KeyHelp { id: keyHelp }

        // Files made, renamed or removed elsewhere (Files, Claude) show within a few seconds: no folder watcher
        Timer { interval: 5000; running: true; repeat: true; onTriggered: store.refresh() }

        // What shows of the tree, the text and Claude at this width. ⌘J or the robot in the corner hides the story's
        // Claude, and the choice is kept (story prefs)
        Panes { id: panes; width: win.width; can: claude.can }
        Process {
            id: prefsReader
            command: store.command.concat(["prefs", "--json"])
            running: true
            stdout: StdioCollector { onStreamFinished: { try { panes.claudeWanted = JSON.parse(text).claude !== "hidden" } catch (e) {} } }
        }
        function showClaude(on, focus) {
            // One pane: going to it and back is only a turn, not a choice about a wide window
            if (panes.onePane) {
                if (on) { panes.go("claude"); Qt.callLater(claude.focusField) }
                else if (panes.at === "claude") { if (panes.from === "text") toText(); else toTree() }
                return
            }
            if (on !== panes.claudeWanted) {
                panes.claudeWanted = on
                Quickshell.execDetached(store.command.concat(["prefs", "--claude", on ? "shown" : "hidden"]))
            }
            if (on && (focus || !panes.claude)) { panes.go("claude"); Qt.callLater(claude.focusField) }
            else if (!on && panes.at === "claude") toTree()
        }
        // c in the tree, ⌘J: the keys into Claude's field (its question card when one waits), the pane shown
        function toClaude() {
            if (!claude.can) { toast.show(claude.why); return }
            showClaude(true, false); panes.go("claude"); Qt.callLater(claude.focusForward)
        }
        function failed(message) { tree.slide.forget(); toast.show(message, { danger: true }) }   // nothing to slide

        // A change to the tree waits for what was written to be saved: a rename or move of the open file would leave a
        // save running behind it with the old name. whenSaved runs them in turn, each once nothing is saving or running.
        property var queue: []
        function whenSaved(fn) { editor.flush(); queue.push(fn); next() }
        function next() {
            if (editor.busy || actions.running) return
            const fn = queue.shift()
            if (fn) { fn(); next() }
            // Right after a reload the draft isn't back yet (live, own): quitting then, its last second would be lost
            else if (quitting && draft.live && !draft.own) draft.quit()
        }
        Connections { target: editor; function onBusyChanged() { win.next() } }
        Connections { target: actions; function onRunningChanged() { win.next() } }
        Connections {
            target: draft
            enabled: win.quitting
            function onLiveChanged() { Qt.callLater(win.next) }
            function onOwnChanged() { Qt.callLater(win.next) }
        }

        // The tree's keyboard, and back to the text
        function toTree() { panes.go("tree"); tree.forceActiveFocus() }
        function toText() { panes.go("text"); editor.focusText() }
        // A panel closed: the keys to where they were, in one pane too
        function back() {
            if (editor.writing) return
            if (panes.onePane && panes.at === "text" && store.file) toText()
            else if (panes.onePane && panes.at === "claude") claude.focusField()
            else toTree()
        }
        // Wide again from Claude alone, where it is hidden: the keys don't stay in it
        Connections {
            target: panes
            function onOnePaneChanged() { if (!panes.onePane && panes.at === "claude" && !panes.claudeWanted) win.toTree() }
        }
        // ⌘\: where the tree made way, it comes back in the others' place
        function turnTree() {
            if (panes.onePane) { if (panes.tree && store.file) toText(); else if (!panes.tree) toTree() }
            else if (panes.tree) {
                panes.treeWanted = false
                if (panes.narrow && panes.at === "tree" && store.file) toText()     // Claude may come in its place
            }
            else {
                panes.treeWanted = true
                if (claude.activeFocus && panes.turns) toTree()
                else panes.side = "tree"
            }
        }
        // ⏎: the text picked written in; a group without a text of its own gets one (its note, its heading in it)
        function write() {
            if (store.file) return toText()
            const row = store.row
            if (row && row.kind === "group") win.whenSaved(() => actions.note(row.id, r => {
                editor.focusNext = true
                editor.carry = 1000000000
                store.follow(r.id)
            }, win.failed))
        }
        // ← and →: a group folded and unfolded; ← on what is in one goes to its group
        function fold(on) {
            const row = store.row
            if (!row) return
            if (row.kind === "group" && row.children && !!store.folded[row.id] !== on) store.fold(row.id, on)
            else if (on && row.parent) store.pick(row.parent)
            else if (!on) win.write()
        }

        // New file, its title asked first: n after the row picked, beside it (a new day after a day, a new file after a
        // day's file); ⇧N in it, last (a file there becomes a group: Day 1.md › Day 1/, its text kept)
        function newFile(under) {
            if (!store.project) return newStory()
            const row = store.row
            const into = under && row ? row.id : ""
            const after = !under && row ? row.id : ""
            const parent = into ? row : after ? store.rows.find(r => r.id === row.parent) : null
            namePanel.ask(parent ? "New file in " + parent.title : "New file", "", title => {
                if (title) win.whenSaved(() => actions.create(title, into, after, r => {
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
        // up, down, in (the last in the one above, which becomes a group if it is a file), out (after its group): its
        // file or folder moves with it
        function move(how) {
            const row = store.row
            if (!row) return
            if (store.file) editor.keepPlace()
            if (how === "up" || how === "down") tree.slide.remember(tree.slideKey(row))
            win.whenSaved(() => actions.move(row.id, how, win.moved, win.failed))
        }
        // No question first: the trash keeps it, and the toast's Undo (⌘Z in the tree) puts it back in its place
        function trash() {
            const row = store.row
            if (!row) return
            const i = store.index
            win.whenSaved(() => actions.trash(row.id, r => {
                // The row below it picked, else the one above (not one that was in it)
                const rest = store.shown.filter(x => x.id !== row.id && !x.id.startsWith(row.id + "/"))
                store.follow(rest.length ? rest[Math.min(i, rest.length - 1)].id : "")
                const what = row.kind === "group" ? r.title + (r.files > 1 ? " and the files in it" : "") : r.title
                toast.show("Moved " + what + " to the trash", { action: "Undo", run: () =>
                    actions.restore(r, back => store.follow(back.id), win.failed) })
            }, win.failed))
        }

        // A draft's id in Claude's reply clicked: the draft shown, in the file it is in (#4118). The ids that are links
        // are those of the drafts there are: the story's, and the open text's as it is now (not saved yet).
        readonly property var draftIds: {
            const ids = store.drafts.map(d => d.id)
            for (const id of Drafts.ids(editor.text)) if (ids.indexOf(id) < 0) ids.push(id)
            return ids
        }
        function openDraft(id) {
            if (editor.showDraft(id)) { panes.go("text"); return }
            const d = store.drafts.find(x => x.id === id)
            const row = d ? store.rows.find(r => r.doc === d.file) : null
            if (!row || row.id === store.picked) {
                toast.show(id + " is no longer a draft: it was accepted or rejected")
                return
            }
            editor.seekDraft(id)
            panes.go("text")
            store.reveal(row.id)
            store.pick(row.id)
        }

        // ⌘K's file (FileJump): picked in the tree, its groups unfolded; where the tree doesn't show, its text
        function goTo(id) {
            if (!store.rows.some(r => r.id === id)) return
            store.reveal(id)
            store.pick(id)
            if (store.file && (panes.onePane || !panes.treeWanted)) toText(); else toTree()
        }

        // The stories: switch, or make a new one with its Overview.md and Characters/
        function storyMenu(anchor) {
            const items = store.projects.map(p => ({ text: p.name, glyph: p.name === store.project ? "book-open-text" : "book",
                detail: p.name === store.project ? "open" : p.files + (p.files === 1 ? " file" : " files"), name: p.name }))
            menu.kind = "story"
            menu.search = items.length > 6
            menu.open(anchor || tree.storyAnchor, items.concat([{ text: "New story…", glyph: "plus", action: "new", line: items.length > 0 }]))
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
            menu.kind = "row"
            menu.search = false
            // Writing and new files, then a line and what renames or moves it, the trash last and apart (#5139); the
            // keys as caps, as Mail's and Files' menus show them
            menu.open(anchor, [
                { text: row.doc ? "Write in it" : "Write a text of its own", glyph: "pencil", keys: "⏎", act: "write" },
                { text: "New file after it", glyph: "file-plus", keys: "n", act: "after" },
                { text: "New file in it", glyph: "folder-plus", keys: "⇧N", act: "under" },
                { text: "Rename", glyph: "text-cursor-input", keys: "r", act: "rename", line: true },
                { text: "Move up", glyph: "arrow-up", keys: "⌥↑", act: "up" },
                { text: "Move down", glyph: "arrow-down", keys: "⌥↓", act: "down" },
                { text: "Move into the one above", glyph: "indent-increase", keys: "⌥→", act: "in" },
                { text: "Move out of its group", glyph: "indent-decrease", keys: "⌥←", act: "out" },
                { text: "Move to the trash", glyph: "trash-2", keys: "Del", act: "trash", line: true }])
        }

        // What was written is saved before Story goes, then what is still running or waiting (next)
        property bool quitting: false
        // leaving: a restart, which comes back to all of it, not the user's own close (StoryKeep)
        function quit(leaving) { keeper.going(!leaving); quitting = true; store.flushRemember(); editor.flush(true); next() }
        // A save that never answers (story.py stuck): gone after a moment all the same; --md5 keeps a cut one out
        Timer { running: win.quitting; interval: 5000; onTriggered: Qt.quit() }

        IpcHandler {
            target: "story"
            function refresh(): void { store.refresh() }
            // `story show NAME`: that story open
            function pick(name: string): void { store.refresh(); win.openStory(name) }
            // The story's Claude: shown or hidden, and a line to it as the pane's field sends it (tests, #4117)
            function claude(shown: bool): void { win.showClaude(shown, false) }
            function ask(text: string): void { win.showClaude(true, false); claude.send(text) }
            // A draft shown as a click on its id in Claude's reply shows it (tests, #4118)
            function draft(id: string): void { win.openDraft(id) }
        }

        // A prompt or a menu has the keys: a turn of the panes would take them from it
        readonly property bool asking: namePanel.visible || menu.shown || fileJump.shown
        // From the text and Claude's field too: what AppKeys does only where the tree has the keys, or has no word for.
        // Not over the key sheet: the key then closes it, as any does (⌘\ went to the text under it, and letters into the file)
        Shortcut { sequence: "F2"; enabled: !namePanel.visible && !sheet.shown; onActivated: win.rename() }
        Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: !namePanel.visible && !sheet.shown; onActivated: win.storyMenu(null) }
        Shortcut { sequences: ["Ctrl+\\", "Meta+\\"]; enabled: !win.asking && !sheet.shown; onActivated: win.turnTree() }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            // The tree is the sidebar and the list in one, so it is the list here. In the tree, not beside it: what the text
            // and Claude's field leave alone must not come to it (Ctrl ↓ would open another file under the writing)
            AppKeys {
                id: keys
                parent: tree
                app: "story"
                c: win.look
                sheet: sheet; list: tree; view: tree.view
                goTo: win.asking || editor.writing ? null : fileJump        // while writing ⌘K is the text's link
                marks: false
                rows: store.shown; index: store.index
                onPicked: i => store.pickAt(i)
                // The ⌘ keys come from the whole window: ⌘⌫ and ⌘Z are the tree's only while it shows and has the keys
                readonly property bool here: tree.activeFocus && panes.tree
                does: ({
                    stepView: d => keys.step(d),
                    views: i => { if (i < store.shown.length) store.pickAt(i) },
                    open: (row, i, key) => key === "l" || key === "→" ? win.fold(false) : win.write(),
                    back: () => win.fold(true),
                    // To the text, as between the sidebar and the page in every app; there Tab nests a list item, and Esc
                    // comes back (a group with no text stays: only ⏎ makes it one)
                    panes: () => { if (store.file) win.write() },
                    close: () => win.write(),
                    "new": () => win.newFile(false),
                    newFolder: () => win.newFile(true),
                    rename: () => win.rename(),
                    "delete": here ? () => win.trash() : null,
                    undo: here ? () => toast.act() : null,
                    // Shown: hidden; else into its field
                    claude: win.asking ? null : () => claude.turn(panes.claude, on => { if (on) win.toClaude(); else win.showClaude(false) }),
                    // While writing, ⌘B is bold (the kit's MarkdownHelp.qml)
                    sidebar: win.asking || editor.writing ? null : () => win.turnTree(),
                    quit: () => win.quit()
                })
                own: ({
                    e: () => win.write(),
                    a: () => win.newFile(true), "⇧N": () => win.newFile(true),
                    s: () => win.storyMenu(null),
                    c: () => win.toClaude(),
                    "⌥↑": () => win.move("up"), "⌥↓": () => win.move("down"),
                    "⌥→": () => win.move("in"), "⌥←": () => win.move("out")
                })
                ownRepeats: ["⌥↑", "⌥↓", "⌥→", "⌥←", "h"]      // h goes on up, group by group, as ← does
            }

            TreeSidebar {
                id: tree
                visible: panes.tree
                Layout.preferredWidth: panes.onePane ? -1 : win.width < 1000 ? 210 : 250
                Layout.fillWidth: panes.onePane
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onOpened: id => win.write()
                onStoryMenu: anchor => win.storyMenu(anchor)
                onRowMenu: (anchor, row) => win.rowMenu(anchor, row)
                onNewFile: win.newFile(false)
                onePane: panes.onePane
                claudeButton: panes.onePane && claude.can
                claudeAsks: claude.ask !== null
                onClaudeAsked: win.toClaude()
                onActiveFocusChanged: if (activeFocus) panes.go("tree")

                // Hidden (⌘B), it keeps the keys but none acts on it out of sight (d would trash): AppKeys, in it, gets none
                // then. ⏎ and Esc write
                Keys.onPressed: e => {
                    if (panes.tree) return
                    win.look.moved(e)
                    const shown = sheet.shown
                    sheet.pressed(e)
                    if (shown) e.accepted = true        // the key that closes it does nothing else, as in AppKeys
                    if (e.accepted || e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
                    e.accepted = [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape].indexOf(e.key) >= 0
                    if (e.accepted) win.write()
                }
            }

            StoryEditor {
                id: editor
                visible: panes.text
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                corner: claudeButton.visible ? claudeButton.width + 32 : 0
                onePane: panes.onePane
                onWritingChanged: if (writing) panes.go("text")     // a new file's text too, once it has been read
                onDone: win.toTree()
                onMessage: (text, danger) => toast.show(text, { danger: danger })
            }
            // The story's Claude, on the right (#4117): a card with room around it, as Tasks' PM pane
            Item {
                visible: panes.claude
                // 45% of what the sidebar leaves, at every width (#4194, Jari): a fixed width read too narrow in a wide
                // window, and at 720 its 360 left the editor ~150 px
                Layout.fillWidth: panes.onePane
                Layout.preferredWidth: panes.onePane ? -1 : (win.width - (tree.visible ? tree.width : 0)) * 0.45
                Layout.fillHeight: true
                StoryClaude {
                    id: claude
                    anchors.fill: parent
                    anchors.topMargin: 14; anchors.bottomMargin: 14; anchors.rightMargin: 14
                    anchors.leftMargin: panes.onePane ? 14 : 0
                    c: win.look
                    store: store
                    toast: toast
                    onHide: win.showClaude(false)
                    onLeave: win.toTree()
                    onOpenItem: ref => win.openDraft(ref)
                    onActiveFocusChanged: if (activeFocus) panes.go("claude")
                    onAskChanged: if (ask && !panes.claude) toast.show("Claude asks you something", { action: "Answer", run: () => win.toClaude(), duration: 8000 })
                    refs: win.draftIds.length ? new RegExp("\\b(" + win.draftIds.join("|") + ")\\b", "g") : null
                    onOpenRef: id => win.openDraft(id)
                }
            }
        }

        // While Claude is hidden: in the window's corner, as in every app that has it (#5131)
        ClaudeButton {
            id: claudeButton
            visible: claude.can && panes.text && !panes.claude     // one pane: the tree has its own
            anchors.right: parent.right; anchors.rightMargin: 24
            anchors.top: parent.top; anchors.topMargin: 20
            c: win.look
            asks: claude.ask !== null
            tip: "Ask Claude about the story"
            onClicked: win.toClaude()
        }

        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            okLabel: "OK"
            onClosed: win.back()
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
                else if (item.act === "after") win.newFile(false)
                else if (item.act === "rename") win.rename()
                else if (item.act === "trash") win.trash()
                else win.move(item.act)
            }
        }

        FileJump {
            id: fileJump
            c: win.look; store: store
            onWent: id => win.goTo(id)
            onStory: name => { win.openStory(name); win.toTree() }
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
        // Two fingers to the right, and the mouse's back button: as the arrow in the header (#6210)
        AppMouseNav { enabled: content.enabled; canBack: panes.onePane && panes.at === "text"; onBack: if (canBack) win.toTree() }

        Component.onCompleted: tree.forceActiveFocus()
    }

    // Where the window is, over a restart, a crash and a reload, and the text not saved yet over the last (#5906, #5080)
    StoryKeep { id: keeper; win: win; store: store; editor: editor; tree: tree; panes: panes; claude: claude }
    // What is written to the story's Claude and not sent, on disk until it is (#5048)
    AppDraft {
        id: draft
        name: "story"
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        leave: () => win.quit(true)
        onFailed: why => win.failed(why)
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
