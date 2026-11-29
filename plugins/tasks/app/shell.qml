import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Status.js" as Status

// Tasks (PLAN.md): the tasks Claude works on. The sidebar picks a view (Needs you, Today, a project, Done), its
// tasks are thick rows (TaskList), and a click opens a task's page (TaskPage): its note and tasks inside, and its
// Claude session's conversation, with Create plan, Do task and Done. The data is the Tasks plugin's (lib/cli.py, the
// same files as the old window's); the sessions are the sessions bar's (topbar/scripts/claude-sessions).
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        title: "Tasks"
        implicitWidth: 1240
        implicitHeight: 820
        color: c.bg
        onClosed: Qt.quit()

        Look { id: c }
        readonly property QtObject look: c
        Cli { id: cli }
        readonly property string helper: cli.helper
        // A task's changes (title, note, due, priority, Later, done, trash) and their ⌘Z, as the old window's (#3874)
        UndoSteps { id: undoSteps; app: win; cli: cli; toast: toast }
        TaskEdits { id: taskEdits; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask }
        readonly property var edits: taskEdits
        readonly property var undos: undoSteps
        readonly property var mover: reorder
        readonly property var listOps: listEdits

        IpcHandler {
            target: "tasks"
            function refresh(): void { win.load() }
            function openSettings(): void {}
            // A task's page by its number, as a click on #N does
            function open(number: int): void { win.openNumber(number) }
            // A row of the sidebar by its name (Needs you, Today, a project, Done)
            function pick(name: string): void {
                const i = win.sources.findIndex(s => s.name.toLowerCase() === name.toLowerCase())
                if (i >= 0) win.pickSource(i)
            }
            function back(): void { win.openId = "" }
            // `tasks new [LIST]`: a new task, in that project (its name or id) when there is one, else the one on show
            function newTask(list: string): void { win.newTask(list) }
            // `tasks search WORDS`: the search with these words, as / and typing them would
            function search(words: string): void { win.openSearch(words) }
        }

        // This checkout's own, not ~/.config's: a worktree of a branch runs beside the live desktop
        readonly property string sessionsScript: Quickshell.shellDir + "/../../../config/topbar/scripts/claude-sessions"
        property var tasks: []
        property var lists: []
        property string today: ""
        property var sessions: []
        property var runs: ({})                 // the turns run inside Tasks (cli.py runs: runs.py), by session
        readonly property var states: {
            const out = {}
            for (const t of tasks) out[t.id] = Status.state(t, sessions, runs)
            return out
        }
        readonly property var sources: Status.sources(tasks, lists, states, today)
        property int source: 1
        // The search shows in place of the view picked, which comes back when it ends (SearchBar)
        property bool searching: false
        property string query: ""
        readonly property var view: searching ? { kind: "search", name: "Search", query: query }
                                              : sources[Math.min(source, sources.length - 1)] || ({})
        // A move's rows before the files say so (Reorder): the next read puts the files' own back
        property var arranged: null
        readonly property var shown: arranged || Status.shown(view, tasks, states, today, day => taskEdits.dayLabel(day, today))
        function arrange(rows, index) { arranged = rows; current = index; keys = true }
        property int current: 0
        property bool keys: false           // the keys have moved in the list: its picked row shows
        property string folder: ""

        // The sidebar gives way in a narrow window (as the old Tasks window's); ⌘B shows or hides it over that
        readonly property int sidebarMin: 640
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin

        // The task whose page is open ("" for the list), and its conversation
        property string openId: ""
        readonly property var openTask: tasks.find(t => t.id === openId) || null
        property var lines: []
        property bool starting: false
        onOpenIdChanged: { lines = []; Qt.callLater(readThread) }

        function load() {
            if (reorder.busy) return            // its last move reads again
            cli.run(["list", "--json", "--view", "all"], (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                if (reorder.busy) return
                tasks = d.tasks
                lists = d.lists
                today = d.now.slice(0, 10)
                arranged = null
                if (keptList) {
                    const i = sources.findIndex(x => x.kind === "list" && x.id === keptList)
                    keptList = ""
                    if (i >= 0) { pickSource(i); return }
                }
                current = Math.max(0, Math.min(current, shown.length - 1))
            })
        }
        // A list made, renamed or brought back (ListEdits, UndoSteps) is picked once the window has read again
        property string keptList: ""
        function keepList(id) { keptList = id }
        function readFolder() {
            if (view.kind !== "list") { folder = ""; return }
            cli.run(["folder", "--json", view.id], d => folder = d ? d.folder : "")
        }
        function readThread() {
            const t = openTask
            if (!t || !t.session) return
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            cli.run(["thread", "--json", t.id], d => {
                if (d && openTask && openTask.id === t.id && JSON.stringify(d.thread) !== JSON.stringify(lines)) lines = d.thread
            })
        }
        function pickSource(i) { endSearch(); source = i; current = 0; openId = ""; readFolder() }

        // The search (/, ⌘F, `tasks search`): the field takes the keys; words given are searched at once
        function openSearch(words) {
            openId = ""
            if (!searching) { searching = true; current = 0 }
            if (words) query = words
            keys = false
            pane = "list"
            Qt.callLater(() => taskList.searchBar.focusField())
        }
        function endSearch() { searching = false; query = "" }
        function closeSearch() { endSearch(); current = 0; keysBack() }
        function searchToList() { keysBack(); if (shown.length) moveTo(0) }
        function open(t) { openId = t.id }
        function openNumber(n) {
            const t = tasks.find(x => x.number === n)
            if (t) open(t); else toast.show("No task #" + n + " here.")
        }

        // Create plan and Do task: a turn of the task's session inside Tasks (work.start, runs.py), no terminal. While
        // a turn runs the same button stops it; a terminal that shows the session is brought forward. A project
        // without a folder asks for one first.
        function start(kind) {
            const t = openTask
            if (!t) return
            const st = states[t.id] || {}
            if (kind === "do" && st.running) {
                cli.run(["stop", "--json", t.id], (d, err) => d ? readRuns.running = true : toast.show(err, { danger: true }))
                return
            }
            if (kind === "do" && st.address) {
                Quickshell.execDetached(["hyprctl", "dispatch", `hl.dsp.focus({window="address:${st.address}"})`])
                return
            }
            starting = true
            cli.run(["start", "--json"].concat(kind === "plan" ? ["--plan"] : []).concat([t.id]), (d, err) => {
                starting = false
                if (d) { toast.show((kind === "plan" ? "Planning #" : d.resumed ? "Going on with #" : "Working on #") + d.number); load(); readRuns.running = true; return }
                if (/no folder/.test(err)) askFolder(t.list_id, t.list, () => start(kind))
                else toast.show(err, { danger: true })
            })
        }
        function askFolder(listId, name, then) {
            ask.open("Where does Claude work on " + name + "?",
                     "A folder on this computer, e.g. ~/dotfiles. Each computer has its own; it isn't synced.",
                     folder, path => cli.run(["folder", "--json", listId, path], (d, err) => {
                         if (!d) { toast.show(err, { danger: true }); return }
                         readFolder()
                         if (then) then()
                     }))
        }
        // The keys' work (TaskKeys.qml): the picked row, moving in the list and the sidebar, and what changes a task
        property string pane: "list"            // where the keys are: the list or the sidebar (Tab)
        function picked() { return keys ? shown[current] || null : null }
        // The first key shows the picked row where it is; the next ones move it
        function move(n) {
            if (!keys) { keys = true; return }
            current = Math.max(0, Math.min(shown.length - 1, current + n))
        }
        function moveTo(i) { keys = true; current = Math.max(0, Math.min(shown.length - 1, i)) }
        function page() { return 6 }
        function switchPane() { pane = pane === "side" || !sidebarShown ? "list" : "side" }
        function sideMove(n) { pickSource(Math.max(0, Math.min(sources.length - 1, source + n))) }
        // A new task in the project named (`tasks new LIST`), else the one on show, else the list a task goes in
        // when none is named (cli.py: Tasks)
        function newTask(name) {
            const n = (name || "").toLowerCase()
            const l = n ? lists.find(x => x.id.toLowerCase() === n || x.name.toLowerCase() === n) : null
            if (n && !l) toast.show("No project called " + name + ": the new task goes in " + (view.kind === "list" ? view.name : "Tasks"))
            if (l) taskEdits.add("", l.id, l.name)
            else if (view.kind === "list") taskEdits.add("", view.id, view.name)
            else taskEdits.add("", "", "")
        }
        // The task's session in a terminal of its own (resumed there), for what the window doesn't do
        function terminal(t) {
            if (!t) return
            if (!t.session) { toast.show("#" + (t.number || "") + " has no session yet: Do task or Create plan starts one."); return }
            cli.run(["terminal", "--json", t.id], (d, err) => d ? toast.show("#" + d.number + " in a terminal") : toast.show(err, { danger: true }))
        }
        function focusMessage() { taskPage.focusMessage() }
        // e: the note as Markdown on the task's page (opened first from the list); w: DuePanel
        function editNote(t) {
            if (!t) return
            if (openId !== t.id) open(t)
            Qt.callLater(taskPage.editNote)
        }
        function editDue(t) { if (t) duePanel.open(t) }
        // chosen: the answers to a question Claude asks (AskUserQuestion), one per question, which allow it
        function permit(allow, chosen) {
            const t = openTask
            if (!t) return
            const answers = []                  // no flatMap in Quickshell's JavaScript
            for (const a of chosen || []) answers.push("--answer", a)
            cli.run(["permit", "--json"].concat(answers, [t.id, allow ? "allow" : "deny"]), (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                toast.show(answers.length ? "Answered" : (allow ? "Allowed: " : "Denied: ") + d.tool)
                readRuns.running = true
            })
        }
        function keysBack() { keyRoot.forceActiveFocus() }
        // A project's menu: the ⋯ by its name, or a right click on it in the sidebar
        function projectMenu(anchor, list) {
            menuList = list
            projectMenuBox.open(anchor, [{ text: "Rename…", act: "rename" },
                                         { text: "Folder for Claude…", act: "folder" },
                                         { text: "Delete…", act: "delete" }])
        }
        property var menuList: null
        TaskKeys { id: taskKeys; app: win }
        function send(text) {
            const t = openTask, st = states[t.id] || {}
            cli.run(["say", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", t.id, text]),
                    (d, err) => {
                        if (!d) { toast.show(err, { danger: true }); return }
                        if (d.queued) toast.show("Claude gets it once this turn ends")
                        readThread(); load(); readRuns.running = true
                    })
        }

        Component.onCompleted: { load(); readFolder(); readSessions.running = true }
        // A sync, Claude's tools or `tasks` in a terminal change the files: lib/watch.py says when (as the old window)
        Process {
            running: true
            command: ["python3", Quickshell.shellDir + "/../lib/watch.py"]
            stdout: SplitParser { onRead: reread.restart() }
        }
        Timer { id: reread; interval: 150; onTriggered: win.load() }
        Timer { interval: 60000; running: true; repeat: true; onTriggered: win.load() }
        // The sessions, as the sessions bar reads them; and the open task's conversation while its session lives
        Process {
            id: readSessions
            command: [win.sessionsScript]
            stdout: StdioCollector {
                onStreamFinished: { try { win.sessions = JSON.parse(text) } catch (e) { win.sessions = [] } }
            }
        }
        Timer { interval: 4000; running: true; repeat: true; onTriggered: if (!readSessions.running) readSessions.running = true }
        // The turns run inside Tasks, a little more often: a running one's end shows soon. A turn that ended reads the
        // tasks again, for its last line
        Process {
            id: readRuns
            command: ["python3", Quickshell.shellDir + "/../lib/cli.py", "runs", "--json"]
            stdout: StdioCollector {
                onStreamFinished: {
                    let r = {}
                    try { r = JSON.parse(text) } catch (e) { return }
                    const ended = Object.keys(r).some(k => (win.runs[k] || {}).at !== r[k].at || (win.runs[k] || {}).running !== r[k].running)
                    win.runs = r
                    if (ended) { win.load(); win.readThread() }
                }
            }
        }
        Timer { interval: 2000; running: true; repeat: true; triggeredOnStart: true; onTriggered: if (!readRuns.running) readRuns.running = true }
        Timer {
            interval: 3000; repeat: true
            running: win.openTask !== null && !!win.openTask.session
            onTriggered: win.readThread()
        }

        Item {
            id: keyRoot
            anchors.fill: parent
            focus: true
            Keys.onPressed: e => {
                if (ask.visible || duePanel.visible || taskPage.editing || listEdits.busy || projectMenuBox.shown
                    || taskList.searchBar.typing) return
                sheet.pressed(e)
                if (e.accepted) return
                if (taskKeys.press(e)) e.accepted = true
            }

            Sidebar {
                id: side
                c: win.look
                visible: win.sidebarShown
                width: visible ? (win.width < 900 ? 208 : 248) : 0
                anchors.top: parent.top; anchors.bottom: parent.bottom
                sources: win.sources
                current: win.searching ? -1 : win.source
                onPicked: i => win.pickSource(i)
                onNewList: listEdits.create()
                onMenu: (i, anchor) => win.projectMenu(anchor, win.sources[i])
            }
            Rectangle { visible: side.visible; anchors.left: side.right; width: 1; height: parent.height; color: c.divider }

            TaskList {
                id: taskList
                anchors.left: side.right; anchors.leftMargin: 1
                anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: !win.openTask
                c: win.look
                view: win.view
                tasks: win.shown
                every: win.tasks
                states: win.states
                folder: win.folder
                current: win.keys ? win.current : -1
                onOpened: t => win.open(t)
                mover: reorder
                query: win.query
                onNewTask: win.newTask("")
                onSetFolder: win.askFolder(win.view.id, win.view.name, null)
                onProjectMenu: anchor => win.projectMenu(anchor, win.view)
                onSearchEdited: text => { win.query = text; win.current = 0 }
                onSearchToList: win.searchToList()
                onSearchClosed: win.closeSearch()
            }
            Reorder { id: reorder; view: taskList.listView; app: win; cli: cli; toast: toast; undos: undoSteps; c: win.look }
            TaskPage {
                id: taskPage
                anchors.left: side.right; anchors.leftMargin: 1
                anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: win.openTask !== null
                c: win.look
                task: win.openTask || ({})
                st: win.openTask ? win.states[win.openTask.id] : ({ kind: "", last: "", address: "" })
                inner: win.openTask ? Status.children(win.openTask, win.tasks).tasks : []
                states: win.states
                lines: win.lines
                backTo: win.view.name || ""
                starting: win.starting
                onBack: win.openId = ""
                onPlan: win.start("plan")
                onWork: win.start("do")
                onTerminal: win.terminal(win.openTask)
                onPermit: (allow, chosen) => win.permit(allow, chosen)
                onToggleDone: taskEdits.toggleDone(win.openTask)
                onToggleBox: k => taskEdits.toggleBox(win.openTask, k)
                onOpenNumber: n => win.openNumber(n)
                onOpenTask: t => win.open(t)
                onAddInside: taskEdits.add(win.openTask.id, "", "")
                onSend: text => win.send(text)
                onLeaveField: win.keysBack()
                onEditDue: win.editDue(win.openTask)
                onLater: taskEdits.later(win.openTask)
                onSaveNote: text => taskEdits.saveNote(win.openTask, text, ok => taskPage.noteSaved(ok))
            }
            DuePanel { id: duePanel; c: win.look; app: win; edits: taskEdits; onVisibleChanged: if (!visible) win.keysBack() }
            ListEdits {
                id: listEdits
                c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask
                behind: null
            }
            AppMenu {
                id: projectMenuBox
                c: win.look
                title: win.menuList ? win.menuList.name : ""
                onPicked: item => {
                    const l = win.menuList
                    if (item.act === "rename") listEdits.rename(l)
                    else if (item.act === "delete") listEdits.remove(l)
                    else if (item.act === "folder") win.askFolder(l.id, l.name, null)
                }
            }
            KeySheet { id: sheet; c: win.look; groups: taskKeys.groups }
            // The keys come back to the window once a question closes
            Ask { id: ask; c: win.look; anchors.fill: parent; onVisibleChanged: if (!visible) win.keysBack() }
            AppToast { id: toast; c: win.look }
        }
    }
}
