import QtQuick
import Quickshell
import Quickshell.Io
import "Status.js" as Status

// `qs ipc call tasks …`, which the `tasks` command and the launcher use. Split from shell.qml (#3932). An Item round
// it: the handler's own properties are its IPC, and app (a QVariant) can't be one.
Item {
    id: root
    required property var app           // shell.qml

    // dropText's and dropFiles': let go over the project named, "pm" the PM's pane, "" the task list (TextDrop.make);
    // "page" the open task's page, whose side on show takes them (TaskPage.dropFiles, #4436)
    function dropIn(text, paths, project) {
        if (project === "page") { app.dropOnPage(paths); return }
        app.whenRead(() => {
            const where = project === "pm" ? "pm" : project ? "project" : "list"
            const i = where === "project" ? app.sources.findIndex(s => s.kind === "list" && s.name.toLowerCase() === project.toLowerCase()) : -1
            app.dropper.make(text, paths, where, i)
        })
    }

    // What's on show, for the sessions bar (#3903): an open task's number, or with none a project (its name), whose
    // project manager is there. The bar (Claude.qml tasksPage) shows that run's chip as active while this window has
    // the focus; it checks the focus itself, so a menu of ours taking the keyboard doesn't make the chip blink.
    readonly property string pageKind: app.openTask ? "task" : app.view.kind === "list" ? "project" : ""
    readonly property string pageValue: app.openTask ? String(app.openTask.number || "")
                                      : pageKind === "project" ? app.view.name || "" : ""
    onPageKindChanged: sendTimer.restart()
    onPageValueChanged: sendTimer.restart()
    // Sent again as the window comes to the front: the bar may have restarted since and know nothing
    Window.onActiveChanged: if (Window.active) sendTimer.restart()
    // A moment's wait: a change of task changes both, and opening one passes through the list
    Timer { id: sendTimer; interval: 100; onTriggered: root.sendPage() }
    Component.onCompleted: sendTimer.restart()
    // The desktop's own Quickshell (no -p: ~/.config/quickshell), where the bar is
    function sendPage() {
        Quickshell.execDetached(["qs", "ipc", "call", "claude", "tasksPage", root.pageKind || "none", root.pageValue || "-"])
    }

    // A project by its name, also one folded under More (#3908); More itself opens or closes it
    function pickNow(name) {
        const l = root.app.lists.find(x => x.name.toLowerCase() === name.toLowerCase())
        const i = root.app.sources.findIndex(s => s.name.toLowerCase() === name.toLowerCase())
        if (l) root.app.pinner.show(l.id)
        else if (i >= 0) root.app.pickSource(i)
    }

    IpcHandler {
        target: "tasks"
        // Its actions too: one added or run by Claude changes no task the window's read would see
        function refresh(): void { root.app.load(); if (root.app.reading) root.app.readActions() }
        // An action or a build ended (lib/action_end.py, #5050): {id, title, result, printed, show} as JSON. "seen" when the
        // window in front shows it, so it isn't notified
        function actionEnded(ended: string): string { return root.app.actionPanel.ended(JSON.parse(ended)) }
        // `tasks result ID`, a notification's Open: what the action's last run printed
        function actionResult(id: string): void { root.app.actionPanel.show(id) }
        // "shown" when the window was hidden (closing only hides it, #3967), for the kit's focus() and open_ipc
        function reveal(): string { if (root.app.visible) return ""; root.app.visible = true; return "shown" }
        function openSettings(): void { root.app.openSettings() }
        // The Ask menu (a) on the open task or the picked row, and its Edit… (#3980), with row N's editor over it
        // (-1: none): for tests and screenshots, which can't press keys in a test window
        function ask(): void { root.app.whenRead(() => root.app.askAbout(root.app.openTask || root.app.picked())) }
        function editAsk(row: int): void { root.app.editAsk(row) }
        // ⌘K's menu (JumpMenu) and w's due menu (DueMenu) on the open task or the picked row: for tests and screenshots,
        // as ask() (#4144)
        function jump(): void { root.app.whenRead(() => root.app.jumper.show()) }
        function due(): void { root.app.whenRead(() => root.app.editDue(root.app.openTask || root.app.picked())) }
        // ↑ in the open task's empty message field (#4052): its last queued message back in the field to change; the
        // words, "" when none waits. For tests and screenshots, as ask()
        function editQueued(): string { return root.app.editQueued() }
        // The user's Done on task N as the window's: one with open tasks inside asks first on its page (#4084). A
        // notification's Done, which can't ask, comes here then (`tasks done-here N`); tests and screenshots too
        function markDone(number: int): void {
            root.app.whenRead(() => {
                const t = root.app.tasks.find(x => x.number === number)
                root.app.openNumber(number)
                if (t && !t.done) root.app.edits.toggleDone(t)
            })
        }
        // Accept plan on task N, as its row's and page's button (#4121): it stays open as an effort, out of Needs you
        function accept(number: int): void {
            root.app.whenRead(() => {
                const t = root.app.tasks.find(x => x.number === number)
                if (t && Status.planReady(t, (root.app.states || {})[t.id] || {})) root.app.edits.accept(t)
            })
        }
        // A task's page by its number, as a click on #N does; in a window just started, once its tasks are read
        function open(number: int): void { root.app.whenRead(() => root.app.openNumber(number)) }
        // `tasks window N`: the task in a window of its own (#4051), as a double click on its row
        function openWindow(number: int): void {
            root.app.whenRead(() => {
                const t = root.app.tasks.find(x => x.number === number)
                if (t) root.app.openWindow(t)
                else { root.app.visible = true; root.app.openNumber(number) }     // its "No task #N here" in sight
            })
        }
        // A row of the sidebar by its name (Needs you, Running, Today, a project, Done)
        function pick(name: string): void { root.app.whenRead(() => root.pickNow(name)) }
        function back(): void { root.app.openId = "" }
        // As the mouse's back (-1) and forward (1) buttons (#3976); answers where the window is then and how many places
        // it has been: "list:ID #42 2/5"
        function step(d: int): string {
            root.app.stepHistory(d)
            const h = root.app.places, v = root.app.view
            return v.kind + ":" + (v.id || v.query || "") + (root.app.openTask ? " #" + root.app.openTask.number : "")
                 + " " + (h.at + 1) + "/" + h.places.length
        }
        // `tasks new [LIST]`: a new task, in that project (its name or id) when there is one, else the one on show
        function newTask(list: string): void { root.app.jumper.newTask(list) }
        // `tasks new [LIST] --inbox ID`: a new task from an Inbox message (#3955), its project asked unless named
        function newFromInbox(id: string, list: string): void { root.app.whenRead(() => root.app.jumper.newFromInbox(id, list)) }
        // `tasks search WORDS`: the search with these words, as / and typing them would
        function search(words: string): void { root.app.openSearch(words) }
        // Task N's inner tasks open or closed under it, as a click on its count (#4120); answers
        // "open", "closed", or "" when the view has none of them under it
        function fold(number: int): string {
            const t = root.app.shown.find(x => x.number === number && !(x.depth > 0)) || root.app.shown.find(x => x.number === number)
            if (!t || !(t.nested > 0)) return ""
            root.app.inners.toggle(t)
            return root.app.inners.open[t.id] ? "open" : "closed"
        }
        // Text as if dragged in and let go (#4274): over the sidebar's project named, "" on the task list, "pm" on the
        // project manager's pane (#4290). For tests and screenshots, as a test window can't be dragged to
        function dropText(text: string, project: string): void { root.dropIn(text, [], project) }
        // The frame as if a drag were held at x, y of the window (TextDrop.pose); -1 -1 ends it. Answers the region:
        // new, pm, project, list, or "" (nowhere)
        function dragOver(x: int, y: int): string { root.app.dropper.pose(x, y); return root.app.dropper.region }
        // Files the same way: their paths, a line each
        function dropFiles(paths: string, project: string): void {
            root.dropIn("", paths.split("\n").filter(p => p.startsWith("/")), project)
        }
        // f's filter (#3898): only bug, feature or idea tasks; "" shows every type again
        function filter(kind: string): void { root.app.setKindFilter(kind) }
        // A project's menu at its sidebar row, as a right click there (#4516). For tests and
        // screenshots, as remote() below
        function projectMenu(name: string): void {
            root.app.whenRead(() => root.app.sideMenu(root.app.sources.findIndex(
                s => s.kind === "list" && s.name.toLowerCase() === name.toLowerCase())))
        }
        // A project's "On another computer…" question, as its menu's row under Folder (#4232): for tests and screenshots,
        // which can't right-click in a test window
        function remote(name: string): void {
            root.app.whenRead(() => {
                const l = root.app.lists.find(x => x.name.toLowerCase() === name.toLowerCase())
                if (l) root.app.projects.askRemote({ listId: l.id, name: l.name, then: null, remote: "" })
            })
        }
    }
}
