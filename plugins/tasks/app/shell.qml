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

        // Compact under 900 (a quarter of the screen is ~740): less room around the sidebar and the pages (#3881)
        Look { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Cli { id: cli }
        readonly property string helper: cli.helper
        // A task's changes (title, note, due, priority, Later, done, trash) and their ⌘Z, as the old window's (#3874)
        UndoSteps { id: undoSteps; app: win; cli: cli; toast: toast }
        TaskEdits { id: taskEdits; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask; askNew: askNew }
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
            // A row of the sidebar by its name (Needs you, Running, Today, a project, Done)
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
        property string now: ""                 // cli.py's "YYYY-MM-DDTHH:MM": a task moved later leaves Needs you till then
        property var sessions: []
        property var runs: ({})                 // the turns run inside Tasks (cli.py runs: runs.py), by session
        readonly property var states: {
            const out = {}
            for (const t of tasks) out[t.id] = Status.state(t, sessions, runs)
            return out
        }
        readonly property var sources: Status.sources(tasks, lists, states, today, now)
        // Each project's icon and colour by its id, for the rows and a task's page (#3882)
        readonly property var looks: { const m = {}; for (const l of lists) m[l.id] = { icon: l.icon, color: l.color }; return m }
        property int source: 2                  // Today (Status.sources) until the first read picks
        property bool opened: false             // the first read has picked where the window opens
        // The search shows in place of the view picked, which comes back when it ends (SearchBar)
        property bool searching: false
        property string query: ""
        readonly property var view: searching ? { kind: "search", name: "Search", query: query }
                                              : sources[Math.min(source, sources.length - 1)] || ({})
        // A move's rows before the files say so (Reorder): the next read puts the files' own back
        property var arranged: null
        readonly property var shown: arranged || Status.shown(view, tasks, states, today, day => taskEdits.dayLabel(day, today), now)
        function arrange(rows, index) { arranged = rows; current = index; keys = true }
        property int current: 0
        property bool keys: false           // the keys have moved in the list: its picked row shows
        property string folder: ""
        property bool worktree: false       // its tasks run in worktrees of their own (#3905)
        property bool landsItself: false    // its runs land without asking, once the tests pass (#3921)

        // The sidebar gives way in a narrow window (as the old Tasks window's); ⌘B shows or hides it over that
        readonly property int sidebarMin: 640
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin

        // A project's manager beside its tasks (PmPane, #3886): wide, a column at the right; narrow, in the list's place
        // when asked for. ⇧M, its button by the project's name and its ✕ show or hide it (pmChoice; null: as wide)
        readonly property bool pmWide: width - side.width >= 980
        property var pmChoice: null
        readonly property bool pmShown: view.kind === "list" && !openTask && (pmChoice !== null ? pmChoice : pmWide)
        function togglePm() { pmChoice = !pmShown }
        function focusPm() { if (view.kind !== "list") return; pmChoice = true; Qt.callLater(pmPane.focusField) }

        property string openId: ""
        readonly property var openTask: tasks.find(t => t.id === openId) || null
        property var lines: []
        property bool starting: false
        onOpenIdChanged: { lines = []; trial = []; Qt.callLater(readThread); Qt.callLater(readTrial) }

        // A reply read (#3920): its page open, with the window in front, marks it (cli.py seen, seen.py), so it leaves
        // Needs you until the next turn. A reply that comes while the page is open and in front is read too
        readonly property bool unreadOpen: openTask !== null && keyRoot.Window.active
                                           && Status.unread(openTask, states[openTask.id] || {})
        onUnreadOpenChanged: if (unreadOpen) Qt.callLater(markSeen)
        property string marking: ""
        function markSeen() {
            const t = openTask
            if (!unreadOpen || marking === t.id) return
            marking = t.id
            // --last=: a line that starts with a dash isn't an option
            cli.run(["seen", "--json", "--last=" + ((states[t.id] || {}).last || ""), t.id], d => { marking = ""; if (d) load() })
        }

        function load() {
            if (reorder.busy) return            // its last move reads again
            cli.run(["list", "--json", "--view", "all"], (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                if (reorder.busy) return
                tasks = d.tasks
                lists = d.lists
                today = d.now.slice(0, 10)
                now = d.now
                arranged = null
                // The window opens on Needs you when something waits there, else Today (Jari, #3885); only the first read
                if (!opened) {
                    opened = true
                    if (sources.length && sources[0].kind === "needs" && sources[0].count > 0) { pickSource(0); return }
                    const todayRow = sources.findIndex(x => x.kind === "today")
                    if (todayRow >= 0) source = todayRow
                }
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
            if (view.kind !== "list") { folder = ""; worktree = false; landsItself = false; return }
            cli.run(["folder", "--json", view.id], d => {
                folder = d ? d.folder : ""; worktree = !!(d && d.worktree); landsItself = !!(d && d.land === "auto")
            })
        }
        function readThread() {
            const t = openTask
            if (!t || !t.session) return
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            cli.run(["thread", "--json", t.id], d => {
                if (d) outbox.seen(t.id, d.thread)
                if (d && openTask && openTask.id === t.id && JSON.stringify(d.thread) !== JSON.stringify(lines)) lines = d.thread
            })
        }
        // Try (#3913): what the open task's worktree has to try, read on opening it and when a turn ends
        property var trial: []
        function readTrial() {
            const t = openTask
            if (!t) return
            cli.run(["try", "--list", "--json", t.id], d => { if (openTask && openTask.id === t.id) trial = d ? d.targets : [] })
        }
        function tryIt() {
            const t = openTask
            if (!t) return
            if (!trial.length) { toast.show("#" + t.number + " has nothing to try: its worktree changes nothing yet."); return }
            if (trial.length === 1 && trial[0].ready) { tryTarget(trial[0].id); return }
            tryMenu.open(taskPage.tryAnchor, trial.map(x => ({ text: x.label + (x.ready ? "" : " (later)"), act: x.id })))
        }
        function tryTarget(id) {
            const t = openTask
            cli.run(["try", "--json", t.id, id], (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                toast.show(d.opened ? d.label + " from #" + d.number + "'s worktree" : d.label + " of #" + d.number + " is open already")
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
        // without a folder asks for one first. A task given (⇧⏎ in the list) starts without opening its page; one just
        // added (New task's ⇧⏎, #3922) whose project has no folder opens, the question over it saying why it waits.
        function start(kind, task, added) {
            const t = task || openTask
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
                if (/no folder/.test(err) && added) {
                    open(t)
                    askFolder(t.list_id, t.list, () => start(kind, t), "#" + t.number + " is added. Claude can start on it once "
                              + t.list + " has a folder on this computer to work in, e.g. ~/dotfiles. Each computer has its own; it isn't synced.")
                }
                else if (/no folder/.test(err)) askFolder(t.list_id, t.list, () => start(kind, t))
                else toast.show(err, { danger: true })
            })
        }
        function askFolder(listId, name, then, why) {
            ask.open("Where does Claude work on " + name + "?",
                     why || "A folder on this computer, e.g. ~/dotfiles. Each computer has its own; it isn't synced.",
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
        // Tab as the arrows: the first one shows the list's picked row (the first task in a window just opened, #3881),
        // the next one goes to the sidebar; back in the list its row shows again
        function switchPane() {
            if (pane === "list" && !keys && shown.length) { keys = true; return }
            pane = pane === "side" || !sidebarShown ? "list" : "side"
            if (pane === "list" && shown.length) keys = true
        }
        function sideMove(n) { pickSource(Math.max(0, Math.min(sources.length - 1, source + n))) }
        // A new task in the project named (`tasks new LIST`), else the open task's (on its page, whatever the view:
        // Jari, #3897), else the one on show, else the list a task goes in when none is named (cli.py: Tasks).
        // On a page it goes beside the task, not inside it: "Add a task inside" under its note does that
        function newTask(name) {
            const n = (name || "").toLowerCase()
            const l = n ? lists.find(x => x.id.toLowerCase() === n || x.name.toLowerCase() === n) : null
            const here = openTask ? { id: openTask.list_id, name: openTask.list } : view.kind === "list" ? view : null
            if (n && !l) toast.show("No project called " + name + ": the new task goes in " + (here ? here.name : "Tasks"))
            if (l) taskEdits.add("", l.id, l.name)
            else if (here) taskEdits.add("", here.id, here.name)
            else if (n) taskEdits.add("", "", "")       // a name that isn't a project: in Tasks, as the toast says
            else pickProject()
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
        // w: the quick moves under the due (DueMenu): the page's due, or the picked row in the list; ⇧W the whole panel
        function editDue(t) {
            if (!t) return
            const anchor = openTask ? taskPage.dueItem : taskList.listView.itemAtIndex(current)
            dueMenu.open(anchor || taskPage, t)
        }
        function editDueAll(t) { if (t) duePanel.open(t) }
        // a: Ask's questions about the task (AskMenu, #3918), under its page's Ask or its row
        function askAbout(t) {
            if (!t) return
            const anchor = openTask ? taskPage.askItem : taskList.listView.itemAtIndex(current)
            askMenu.open(anchor || taskPage, t)
        }
        function started() { load(); readRuns.running = true }     // a turn begun: its state read soon
        // ⌘K: a jump to another project (Jari, #3881), the kit's menu in the window's middle: typing narrows it, ⏎ goes.
        // The projects first, as that is what one jumps between, then the views
        // n outside a project (Today, Upcoming…): its project asked first, in ⌘K's menu with the projects alone, then its
        // title (Jari, #3881)
        property bool jumpForNew: false
        function pickProject() {
            jumpForNew = true
            jumpMenu.open(null, sources.map((s, i) => ({ text: s.name, detail: s.count ? String(s.count) : "", index: i,
                                                         section: "New task in", list: s.kind === "list" })).filter(r => r.list))
        }
        function jump() {
            jumpForNew = false
            const rows = sources.map((s, i) => ({ text: s.name, detail: s.count ? String(s.count) : "", index: i,
                                                 section: s.kind === "list" ? "Projects" : "Views", list: s.kind === "list" }))
            jumpMenu.open(null, rows.filter(r => r.list).concat(rows.filter(r => !r.list)))
        }
        // chosen: the answers to a question Claude asks (AskUserQuestion), one per question, which allow it
        function permit(allow, chosen) {
            const t = openTask
            if (!t) return
            const answers = []                  // no flatMap in Quickshell's JavaScript
            for (const a of chosen || []) answers.push("--answer", a)
            // The answers show in the thread at once, as said, until the conversation has them (#3926)
            const sent = answers.length ? outbox.answer(t.id, lines, (states[t.id] || {}).ask, chosen) : 0
            cli.run(["permit", "--json"].concat(answers, [t.id, allow ? "allow" : "deny"]), (d, err) => {
                if (!d) {
                    if (sent) outbox.set(t.id, sent, "failed", err)
                    else toast.show(err, { danger: true })
                    return
                }
                if (sent) outbox.set(t.id, sent, "sent")
                else toast.show((allow ? "Allowed: " : "Denied: ") + d.tool)
                readRuns.running = true
            })
        }
        function keysBack() { keyRoot.forceActiveFocus() }
        // A project's menu: the ⋯ by its name, or a right click on it in the sidebar
        function projectMenu(anchor, list) {
            menuList = list
            // Whether its tasks get worktrees is this computer's, read now: the menu says which way it switches it
            cli.run(["folder", "--json", list.id], d => {
                const on = !!(d && d.worktree)
                const items = [{ text: "Rename…", act: "rename" },
                               { text: "Icon and colour…", act: "look" },
                               { text: "Set folder for Claude…", act: "folder" }]
                if (d && d.folder)
                    items.push({ text: on ? "Work in the folder itself" : "A worktree for each task", act: on ? "worktree-off" : "worktree-on" })
                // Land: ask (one question in the run's thread) or auto (lands once its tests pass), #3921
                if (on)
                    items.push(d.land === "auto" ? { text: "Ask before landing", act: "land-ask" }
                                                 : { text: "Land without asking", act: "land-auto" })
                items.push({ text: "Delete…", act: "delete" })
                projectMenuBox.open(anchor, items)
            })
        }
        function setWorktree(l, on) {
            cli.run(["folder", "--json", "--worktree", on ? "on" : "off", l.id], (d, err) => {
                if (err) { toast.show(err, { danger: true }); return }
                toast.show(on ? l.name + "'s tasks run in worktrees of their own" : l.name + "'s tasks run in its folder")
                readFolder()
            })
        }
        function setLand(l, auto) {
            cli.run(["folder", "--json", "--land", auto ? "auto" : "ask", l.id], (d, err) => {
                if (err) { toast.show(err, { danger: true }); return }
                toast.show(auto ? l.name + "'s runs land by themselves once their tests pass" : l.name + "'s runs ask before they land")
                readFolder()
            })
        }
        property var menuList: null
        TaskKeys { id: taskKeys; app: win; toast: toast }
        Outbox { id: outbox }
        function send(text) {
            const t = openTask, st = states[t.id] || {}
            // While Claude's question waits, what is written answers it (as an option written in), rather than waiting
            // in a queue behind the question it can't get past (Jari, #3885); the card has no Skip since
            const ask = st.ask
            if (ask && ask.tool === "AskUserQuestion") {
                permit(true, ((ask.input || {}).questions || []).map(() => text))
                return
            }
            // In the thread at once, faint until the session has it, Queued while a turn runs, red if it didn't go (#3926)
            const sent = outbox.add(t.id, text, lines)
            cli.run(["say", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", t.id, text]),
                    (d, err) => {
                        if (!d) { outbox.set(t.id, sent, "failed", err); return }
                        outbox.set(t.id, sent, d.queued ? "queued" : "sent")
                        readThread(); load(); readRuns.running = true
                    })
        }
        function retry(line) {
            const again = outbox.again(openId, line)
            if (again.chosen) permit(true, again.chosen)
            else send(again.text)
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
                    if (ended) { win.load(); win.readThread(); win.readTrial() }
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
                if (ask.visible || askNew.visible || duePanel.visible || duePopup.shown || dueMenu.shown || priorityMenu.shown || jumpMenu.shown || taskPage.editing
                    || listEdits.busy || projectMenuBox.shown || projectLook.visible
                    || taskList.searchBar.typing) return
                c.moved(e)                      // Tab and the arrows show the keys' frame (AppPointer)
                sheet.pressed(e)
                if (e.accepted) return
                if (taskKeys.press(e)) e.accepted = true
            }

            AppPointer { c: win.look }          // the pointer hides the keys' frame

            Sidebar {
                id: side
                c: win.look
                visible: win.sidebarShown
                width: visible ? (win.width < 900 ? 209 : 249) : 0      // with the kit's line at its right
                anchors.top: parent.top; anchors.bottom: parent.bottom
                sources: win.sources
                current: win.searching ? -1 : win.source
                active: win.pane === "side"
                onPicked: i => win.pickSource(i)
                onNewList: listEdits.create()
                onMenu: (i, anchor) => win.projectMenu(anchor, win.sources[i])
            }

            TaskList {
                id: taskList
                anchors.left: side.right
                anchors.right: win.pmShown && win.pmWide ? pmPane.left : parent.right
                anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: !win.openTask && !(win.pmShown && !win.pmWide)
                c: win.look
                view: win.view
                pmOn: win.pmShown
                onTogglePm: win.togglePm()
                tasks: win.shown
                every: win.tasks
                states: win.states
                looks: win.looks
                folder: win.folder
                worktree: win.worktree
                landsItself: win.landsItself
                current: win.keys ? win.current : -1
                active: win.pane === "list"
                onOpened: t => win.open(t)
                onCopyNumber: t => taskEdits.copyNumber(t)
                mover: reorder
                dragOut: taskDrag
                query: win.query
                onNewTask: win.newTask("")
                onSetFolder: win.askFolder(win.view.id, win.view.name, null)
                onProjectMenu: anchor => win.projectMenu(anchor, win.view)
                onSearchEdited: text => { win.query = text; win.current = 0 }
                onSearchToList: win.searchToList()
                onSearchClosed: win.closeSearch()
            }
            PmPane {
                id: pmPane
                visible: win.pmShown
                anchors.right: parent.right; anchors.rightMargin: win.look.pad + 16
                anchors.top: parent.top; anchors.topMargin: win.look.top
                anchors.bottom: parent.bottom; anchors.bottomMargin: 24
                // Wide: beside the list, a little under half; narrow: the list's place
                width: win.pmWide ? Math.round((parent.width - side.width) * 0.42)
                                  : parent.width - side.width - 1 - 2 * (win.look.pad + 16)
                c: win.look
                app: win; cli: cli; toast: toast
                view: win.view
                onHide: { win.pmChoice = false; win.keysBack() }
                onChanged: { win.load(); readRuns.running = true }
            }
            // A task dragged out of the window, as a line Claude reads it by (TaskDrag.qml, #3881)
            TaskDrag { id: taskDrag; c: win.look; sidebar: side; edits: taskEdits }
            Reorder { id: reorder; view: taskList.listView; app: win; cli: cli; toast: toast; undos: undoSteps; c: win.look }
            TaskPage {
                id: taskPage
                anchors.left: side.right
                anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: win.openTask !== null
                c: win.look
                task: win.openTask || ({})
                st: win.openTask ? win.states[win.openTask.id] : ({ kind: "", last: "", address: "" })
                inner: win.openTask ? Status.children(win.openTask, win.tasks).tasks : []
                states: win.states
                lines: outbox.merged(win.openId, win.lines)
                backTo: win.view.name || ""
                look: win.openTask ? win.looks[win.openTask.list_id] || ({}) : ({})
                starting: win.starting
                onBack: win.openId = ""
                onCopyNumber: taskEdits.copyNumber(win.openTask)
                onPlan: win.start("plan")
                onWork: win.start("do")
                onTerminal: win.terminal(win.openTask)
                trial: win.trial
                onTryIt: win.tryIt()
                onAsk: win.askAbout(win.openTask)
                onPermit: (allow, chosen) => win.permit(allow, chosen)
                // Done goes back to the list, the task finished with (Jari, #3885); Open again stays on the page
                onToggleDone: { const t = win.openTask; taskEdits.toggleDone(t); if (t && !t.done) win.openId = "" }
                onToggleBox: k => taskEdits.toggleBox(win.openTask, k)
                onOpenNumber: n => win.openNumber(n)
                onOpenTask: t => win.open(t)
                onAddInside: taskEdits.add(win.openTask.id, "", "")
                onSend: text => win.send(text)
                onRetry: line => win.retry(line)
                onDiscard: line => outbox.discard(win.openId, line)
                onLeaveField: win.keysBack()
                onEditDue: win.editDue(win.openTask)
                onPickDue: anchor => dueMenu.open(anchor, win.openTask)
                onPickPriority: anchor => {
                    const p = win.openTask ? win.openTask.priority || "normal" : "normal"
                    priorityMenu.open(anchor, [{ text: "High", id: "high", detail: p === "high" ? "now" : "" },
                                               { text: "Normal", id: "normal", detail: p === "normal" ? "now" : "" },
                                               { text: "Low", id: "low", detail: p === "low" ? "now" : "" }])
                }
                onLater: taskEdits.later(win.openTask)
                onSaveNote: text => taskEdits.saveNote(win.openTask, text, ok => taskPage.noteSaved(ok))
            }
            DuePanel { id: duePanel; c: win.look; app: win; edits: taskEdits; onVisibleChanged: if (!visible) win.keysBack() }
            // The due and the priority from their own places on a task's page (#3881)
            DuePopup { id: duePopup; c: win.look; edits: taskEdits; onClosed: win.keysBack() }
            AppMenu {
                id: jumpMenu
                c: win.look
                placeholder: win.jumpForNew ? "Project for the new task" : "Go to a project"
                menuWidth: 360
                onPicked: item => {
                    const s = win.sources[item.index]
                    if (win.jumpForNew) taskEdits.add("", s.id, s.name); else win.pickSource(item.index)
                }
                onClosed: win.keysBack()
            }
            DueMenu { id: dueMenu; c: win.look; edits: taskEdits; popup: duePopup; today: win.today; onClosed: win.keysBack() }
            AskMenu { id: askMenu; c: win.look; app: win; cli: cli; toast: toast; onClosed: win.keysBack() }
            AppMenu {
                id: priorityMenu
                c: win.look
                title: "Priority"
                menuWidth: 220
                onPicked: item => { if (win.openTask && item.id !== (win.openTask.priority || "normal")) taskEdits.save(win.openTask, { priority: item.id }) }
                onClosed: win.keysBack()
            }
            ListEdits {
                id: listEdits
                c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask
                behind: null
            }
            ProjectLook { id: projectLook; c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps }
            AppMenu {
                id: tryMenu
                c: win.look
                title: "Try"
                onPicked: item => win.tryTarget(item.act)
            }
            AppMenu {
                id: projectMenuBox
                c: win.look
                title: win.menuList ? win.menuList.name : ""
                onPicked: item => {
                    const l = win.menuList
                    if (item.act === "rename") listEdits.rename(l)
                    else if (item.act === "look") projectLook.open(l)
                    else if (item.act === "delete") listEdits.remove(l)
                    else if (item.act === "folder") win.askFolder(l.id, l.name, null)
                    else if (item.act === "worktree-on" || item.act === "worktree-off") win.setWorktree(l, item.act === "worktree-on")
                    else if (item.act === "land-auto" || item.act === "land-ask") win.setLand(l, item.act === "land-auto")
                }
            }
            KeySheet { id: sheet; c: win.look; groups: taskKeys.groups }
            // The keys come back to the window once a question closes
            // A title or a folder asked for: the kit's question, whose look came from here (#3885). open() as the old Ask's:
            // its hint second, and an empty answer is no answer
            AppPrompt {
                id: ask
                c: win.look
                onClosed: win.keysBack()
                function open(title, hint, initial, then) { ask.ask(title, initial, text => { if (text) then(text) }, -1, hint) }
            }
            // New task's own (TaskEdits.add): ⏎ adds, ⇧⏎ adds and does it (#3922), both as buttons under the field
            AppPrompt {
                id: askNew
                c: win.look
                altLabel: "Add and do"
                onClosed: win.keysBack()
                function open(title, then, alt) {
                    askNew.ask(title, "", text => { if (text) then(text) }, -1, "", text => { if (text) alt(text) })
                }
            }
            AppToast { id: toast; c: win.look }
        }
    }
}
