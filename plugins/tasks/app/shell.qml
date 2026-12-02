import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Status.js" as Status

// Tasks (PLAN.md): the tasks Claude works on. The sidebar picks a view (Needs you, Today, a project, Done), its
// tasks are thick rows (TaskList), and a click opens a task's page (TaskPage): its note and tasks inside, and its
// Claude session's conversation, with Do task, Ask (Create plan first, AskMenu) and Done. The data is the Tasks plugin's (lib/cli.py, the
// same files as the old window's); the sessions are the sessions bar's (topbar/scripts/claude-sessions).
ShellRoot {
    id: shell
    // The view, the open task and what is written come back after Quickshell's reload on save (#4011). Out here, at
    // the top: its PersistentProperties inside the window wasn't matched to the old one, and came back empty
    ViewKeep { id: viewKeep; app: win; history: history; page: taskPage; pm: pmPane }
    FloatingWindow {
        id: win
        title: "Tasks"
        implicitWidth: 1240
        implicitHeight: 820
        color: c.bg
        // Closing hides the window and Tasks stays (#3967): `tasks task N` from the sessions bar then shows a page in
        // ~100-150 ms instead of a cold start's ~820 ms. The cost is its memory (~290 MB); its polling (below) rests
        // while hidden. `tasks quit` ends it; `tasks` shows it again over IPC (TasksIpc reveal, kit/app.sh focus).
        onClosed: visible = false
        // Shown again: what rested while hidden is read at once, so the page isn't left behind
        // and no row is picked: the window opens on its view as a new one does (#4156)
        onVisibleChanged: if (visible && opened) { unpick(); load(); readSessions.running = true; readRuns.running = true; readThread() }

        // Compact under 900 (a quarter of the screen is ~740): less room around the sidebar and the pages (#3881)
        Look { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Cli { id: cli }
        // The open task's conversation is read apart from the rest: a page opened from the sessions bar shouldn't wait
        // behind a read of every list (~0.4 s) or a change on its way (#3956)
        Cli { id: threadCli }
        readonly property string helper: cli.helper
        // A task's changes (title, note, due, priority, Later, done, trash) and their ⌘Z, as the old window's (#3874)
        UndoSteps { id: undoSteps; app: win; cli: cli; toast: toast }
        TaskEdits { id: taskEdits; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask; askNew: askNew; confirm: doneAsk }
        readonly property var edits: taskEdits
        readonly property var undos: undoSteps
        readonly property var mover: reorder
        readonly property var listOps: listEdits
        readonly property var work: taskRuns
        readonly property var jumper: jumpMenu
        // A new task from an Inbox message (#3955): the message read, and its #N given back
        InboxDraft { id: inboxDraft; toast: toast }
        readonly property var inbox: inboxDraft
        readonly property var pinner: projectPins
        TasksIpc { app: win }

        // This checkout's own, not ~/.config's: a worktree of a branch runs beside the live desktop
        readonly property string sessionsScript: Quickshell.shellDir + "/../../../config/topbar/scripts/claude-sessions"
        property var tasks: []
        property var lists: []
        property string today: ""
        property string now: ""                 // cli.py's "YYYY-MM-DDTHH:MM": a task moved later leaves Needs you till then
        property var sessions: []
        property var runs: ({})                 // the turns run inside Tasks (cli.py runs: runs.py), by session
        property string sessionsText: ""       // their outputs as they came: a read the same as the last sets nothing
        property string runsText: ""
        readonly property var states: {
            const out = {}, counts = Status.innerCounts(tasks)
            for (const t of tasks) out[t.id] = Status.state(t, sessions, runs, counts)
            return out
        }
        readonly property var sources: Status.sources(tasks, lists, states, today, now, projectPins.fold)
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
        // f shows one type's tasks only (KindMenu, #3898), in every view and the search
        readonly property string kindFilter: kindMenu.filter
        // Today's and Upcoming's inner tasks under their own, open from its count (Status.nest, InnerFold, #4120)
        readonly property var shown: arranged || Status.nest(Status.shown(view, tasks, states, today, day => taskEdits.dayLabel(day, today), now, lists)
                                                     .filter(t => !kindFilter || t.kind === kindFilter), view, tasks, innerFold.open)
        InnerFold { id: innerFold; app: win }
        readonly property var inners: innerFold     // TaskKeys' Space
        function arrange(rows, index) { arranged = rows; current = index; keys = true }
        // The list's picked row, -1 for none: a view comes with none, and the first ↓ ↑ j k or a click picks one
        // (#4156). The first row picked at once looked like the keys' place before any key was pressed
        property int current: -1
        property bool keys: false           // the keys have moved in the list: its picked row shows
        function unpick() { current = -1; keys = false }
        // Several tasks marked at once (Marks, #3928): another view drops them, a read the ones gone from it
        Marks { id: markSet; app: win }
        readonly property var marks: markSet
        // x and p: tasks cut, to move into a project or inside a task (#4125)
        CutTasks { id: cutTasks; app: win; edits: taskEdits; toast: toast }
        readonly property var clip: cutTasks
        readonly property string viewKey: (view.kind || "") + ":" + (view.id || "")
        onViewKeyChanged: { markSet.clear(); Qt.callLater(history.note) }
        onQueryChanged: Qt.callLater(history.note)
        // The mouse's back and forward buttons (#3976): the places the window has been, as a browser's
        History { id: history; app: win; onMoved: viewKeep.savePlaces() }
        readonly property var places: history          // TasksIpc's step
        // Not while a field holds what is being written (a message, the note): a step would take it from its task
        function stepHistory(d) {
            if (taskPage.editing) return
            const f = keyRoot.Window.activeFocusItem
            if (f && typeof f.text === "string" && f.text.length && !taskList.searchBar.typing) return
            if (d < 0) history.back(); else history.forward()
        }
        onShownChanged: markSet.prune()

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
        function focusPm() { if (view.kind !== "list") return; pmChoice = true; Qt.callLater(pmPane.focusForward) }
        function startPm() { if (view.kind !== "list") return; pmChoice = true; pmPane.startKey() }

        property string openId: ""
        readonly property var openTask: tasks.find(t => t.id === openId) || null
        property var lines: []
        // A page shows the conversation read before, its own, while it is read again (#3956)
        ThreadCache { id: threads; app: win }
        readonly property var threadCache: threads          // a task's own window's (TaskWindow) too
        // A task in a window of its own (TaskWindows, #4051): a double click on its row, ⇧O, `tasks window N`
        function openWindow(t) { taskWindows.open(t) }
        // While one is open, the reads below go on with this window hidden: that one shows what they read
        readonly property bool reading: visible || taskWindows.count > 0
        onOpenIdChanged: { Qt.callLater(history.note); lines = threads.get(openId) || []; taskRuns.trial = []; Qt.callLater(readThread); Qt.callLater(taskRuns.readTrial); Qt.callLater(taskRuns.readAccount) }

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
            cli.run(["list", "--json", "--view", "all"], (d, err, text) => {
                if (!d) { toast.show(err, { danger: true }); return }
                if (reorder.busy) return
                // The same as the last read (a run's end, a file written back as it was): nothing to redo. A read
                // set anew works out every task's state and the rows again, 10–60 ms the window can't draw in: a
                // hitch in what is being typed (#3957)
                if (text === loadedText && opened && !arranged && !keptList) return
                loadedText = text
                // The view on show stays when the rows above it change (a project pinned, made or gone, here or on
                // another computer): its row is found again by what it is
                // Not on the first read: the view then is source's placeholder, which the first read picks itself
                const was = searching || !opened ? null : view
                tasks = d.tasks
                lists = d.lists
                today = d.now.slice(0, 10)
                now = d.now
                arranged = null
                // The window opens on Needs you when something waits there, else Today (Jari, #3885); only the first read,
                // and after a reload on save the view it was on instead (ViewKeep, #4011)
                if (!opened) {
                    opened = true
                    Qt.callLater(afterFirstRead)
                    if (viewKeep.restore()) return
                    if (sources.length && sources[0].kind === "needs" && sources[0].count > 0) { pickSource(0); return }
                    const todayRow = sources.findIndex(x => x.kind === "today")
                    if (todayRow >= 0) source = todayRow
                }
                if (keptList) {
                    const i = sources.findIndex(x => x.kind === "list" && x.id === keptList)
                    keptList = ""
                    if (i >= 0) { pickSource(i); return }
                }
                if (was && was.kind) refind(was)
                if (current >= 0) current = Math.min(current, shown.length - 1)
            })
        }
        // A list made, renamed or brought back (ListEdits, UndoSteps) is picked once the window has read again
        property string keptList: ""
        property string loadedText: ""     // load()'s last output, as it came
        function keepList(id) { keptList = id }
        function readThread() {
            const t = openTask
            if (!t || !t.session) return
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            threadCli.run(["thread", "--json", t.id], d => {
                if (d) { talk.outbox.seen(t.id, d.thread); threads.keep(t.id, d.thread) }
                if (d && openTask && openTask.id === t.id && JSON.stringify(d.thread) !== JSON.stringify(lines)) lines = d.thread
            })
        }
        function pickSource(i) {
            const row = sources[i]
            if (row && row.kind === "more") { projectPins.toggle(); return }      // More folds or unfolds (#3908)
            const moved = row ? projectPins.picked(row) : -1
            endSearch(); source = moved >= 0 ? moved : i; unpick(); openId = ""; projectMenu.readFolder()
        }
        // The view on show picked again where its row is now, found by its kind and project (a project unpinned
        // meanwhile stays under a closed More); its index, -1 if it is gone
        function refind(row) {
            const at = () => sources.findIndex(s => s.kind === row.kind && (s.id || "") === (row.id || ""))
            let i = at()
            if (i < 0 && row.kind === "list" && lists.some(l => l.id === row.id)) { projectPins.keep = row.id; i = at() }
            if (i >= 0) source = i
            return i
        }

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
        function closeSearch() { endSearch(); unpick(); keysBack() }
        function searchToList() { keysBack(); if (shown.length) moveTo(0) }
        // Opened by a click too: the keys come back from a message field (the PM's, a page's), so x d a act on the
        // task at once; what was written there stays (#3947)
        function open(t) { openId = t.id; keysBack() }
        // `tasks task N` and `tasks project LIST` on a window just started: its IPC answers before the tasks are read
        // (~0.4 s), so what it asks waits for the first read instead of finding nothing (#3956)
        property var waiting: null
        function whenRead(f) { if (opened) f(); else waiting = f }
        function afterFirstRead() { history.note(); const f = waiting; waiting = null; if (f) f() }
        function openNumber(n) {
            const t = tasks.find(x => x.number === n)
            if (t) open(t); else toast.show("No task #" + n + " here.")
        }

        function askFolder(listId, name, then, why) { projectMenu.askFolder(listId, name, then, why) }
        // The keys' work (TaskKeys.qml): the picked row, moving in the list and the sidebar, and what changes a task
        property string pane: "list"            // where the keys are: the list or the sidebar (Tab)
        function picked() { return keys ? shown[current] || null : null }
        // The first key shows a row picked but hidden (the search's first) where it is; the next ones move it
        // ↓ ↑ j k pick the task the pointer last moved onto, before going on from the picked one, even as the first key; with
        // neither, from the top row in sight (AppLook.stepFrom, #4155, #4156)
        function move(n) {
            if (!shown.length) return
            const pointed = c.pointedRow && c.rowIndex(taskList.listView, c.pointedRow) >= 0
            if (!keys && current >= 0 && !pointed) { keys = true; return }
            keys = true
            current = Math.max(0, Math.min(shown.length - 1, c.stepFrom(taskList.listView, current, n)))
        }
        function moveTo(i) { keys = true; current = Math.max(0, Math.min(shown.length - 1, i)) }
        function page() { return 6 }
        // Tab as the arrows: the first one shows the list's picked row (with none, the top one in sight: #3881, #4156),
        // the next one goes to the sidebar; back in the list its row shows again
        function switchPane() {
            if (pane === "list" && !keys && shown.length) { showPicked(); return }
            pane = pane === "side" || !sidebarShown ? "list" : "side"
            if (pane === "list" && shown.length) showPicked()
        }
        function showPicked() {
            if (current < 0) current = Math.min(c.topRow(taskList.listView), shown.length - 1)
            keys = true
        }
        // More isn't a view: the keys pass over it (⏎ on nothing opens it: ⌘K finds every project)
        function sideMove(n) {
            let i = Math.max(0, Math.min(sources.length - 1, source + n))
            if (sources[i] && sources[i].kind === "more") i = i + n >= 0 && i + n < sources.length ? i + n : source
            pickSource(i)
        }
        function focusMessage() { taskPage.focusMessage() }
        function editQueued() { return openTask ? taskPage.editQueued() : "" }
        function focusForward() { taskPage.focusForward() }
        function innerKey(e) { return taskPage.innerKey(e) }
        function toggleNote() { taskPage.toggleNote() }
        // e: the note as Markdown on the task's page (opened first from the list); w: DuePanel
        function editNote(t) {
            if (!t) return
            if (openId !== t.id) open(t)
            Qt.callLater(taskPage.editNote)
        }
        // w: the quick moves under the due (DueMenu): the page's due, or the marked ones in the list (#4098), else its
        // picked row; ⇧W the whole panel
        function editDue(t) {
            const ts = !openTask && marks.count ? marks.tasks : t ? [t] : []
            if (!ts.length) return
            const anchor = openTask ? taskPage.dueItem : taskList.listView.itemAtIndex(current)
            dueMenu.open(anchor || taskPage, ts.length > 1 ? ts : ts[0])
        }
        function editDueAll(t) { if (t) duePanel.open(t) }
        // b: the type (KindMenu, #3898) of the page's task, else the marked ones or the picked row; f: show one type
        function pickKind(t) {
            const ts = !openTask && marks.count ? marks.tasks : t ? [t] : []
            const anchor = openTask ? taskPage.kindItem : taskList.listView.itemAtIndex(current)
            kindMenu.pick(anchor || taskPage, ts)
        }
        function pickKindFilter() { kindMenu.pickFilter(taskList.filterItem) }
        function setKindFilter(k) { kindMenu.filter = ["bug", "feature", "idea"].indexOf(k) >= 0 ? k : ""; unpick() }
        // a: Ask's questions about the task (AskMenu, #3918), under its page's Ask or its row
        // the marked ones in the list, when there are any (#3928)
        function askAbout(t) {
            const ts = !openTask && marks.count ? marks.tasks : t ? [t] : []
            if (!ts.length) return
            const anchor = openTask ? taskPage.askItem : taskList.listView.itemAtIndex(current)
            askMenu.open(anchor || taskPage, ts)
        }
        // ⌘,, the sidebar's gear, `tasks settings` (SettingsPanel, #3930)
        function openSettings() { settingsPanel.open() }
        // The Ask menu's Edit… (AskEdit, #3980): its rows, Create plan and the questions
        function editAsk(row) { askEdit.open(row) }
        function started() { load(); pollRuns() }     // a turn begun: its state read soon
        function pollRuns() { readRuns.running = true }
        // The field that has them lets go first: keyRoot taking the focus alone may leave a field inside it with it
        function keysBack() {
            const f = keyRoot.Window.activeFocusItem
            if (f && f !== keyRoot) f.focus = false
            keyRoot.forceActiveFocus()
        }
        // A key a field writing a message (the task's or the PM's) left unused comes up to keyRoot: an arrow at its
        // first or last line, Backspace in an empty one. Taken as the app's, it changed the task or the view under
        // the text (#4045). Only Esc leaves the field; ⌘ keys still work from it (⌘K, ⌘F …). Answers whether it was
        // such a key, now spent.
        function fieldKey(e) {
            const f = keyRoot.Window.activeFocusItem
            if (!f || f === keyRoot || f.readOnly !== false || typeof f.cursorPosition !== "number") return false
            if (e.key === Qt.Key_Escape) { keysBack(); e.accepted = true; return true }
            if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return false
            e.accepted = true
            return true
        }
        TaskKeys { id: taskKeys; app: win; toast: toast }
        // What is written on the open task's page and the question card's answers, shown in its thread at once (#3926)
        TaskTalk {
            id: talk
            app: win; cli: cli; toast: toast
            onSent: { win.readThread(); win.load(); readRuns.running = true }
            onAnswered: readRuns.running = true
        }

        Component.onCompleted: { load(); projectMenu.readFolder(); readSessions.running = true }
        // A sync, Claude's tools or `tasks` in a terminal change the files: lib/watch.py says when (as the old window)
        Process {
            running: true
            command: ["python3", Quickshell.shellDir + "/../lib/watch.py"]
            stdout: SplitParser { onRead: reread.restart() }
        }
        Timer { id: reread; interval: 150; onTriggered: win.load() }
        // The files' changes are read while hidden too (watch.py above), so a page opened over IPC finds a new task
        Timer { interval: 60000; running: win.reading; repeat: true; onTriggered: win.load() }
        // The sessions, as the sessions bar reads them; and the open task's conversation while its session lives
        Process {
            id: readSessions
            // The sessions bar's own scan (Claude.qml keeps it every 4 s) while it is younger than 6 s, not a second
            // one: 0.27 s of a core each time (#3999). Without the bar running, this one scans
            command: [win.sessionsScript.replace(/claude-sessions$/, "cached"), "claude-sessions", "6000", win.sessionsScript]
            stdout: StdioCollector {
                // Mostly the same as 4 s ago: then nothing is set. A new array, even an equal one, works out every
                // task's state, the sidebar and the rows again, up to 26 ms in which a key typed doesn't show (#3957)
                onStreamFinished: {
                    if (text === win.sessionsText) return
                    win.sessionsText = text
                    try { win.sessions = JSON.parse(text) } catch (e) { win.sessions = [] }
                }
            }
        }
        Timer { interval: 4000; running: win.reading; repeat: true; onTriggered: if (!readSessions.running) readSessions.running = true }
        // The turns run inside Tasks, a little more often: a running one's end shows soon. A turn that ended reads the
        // tasks again, for its last line
        Process {
            id: readRuns
            command: ["python3", Quickshell.shellDir + "/../lib/cli.py", "runs", "--json"]
            stdout: StdioCollector {
                onStreamFinished: {
                    // As the sessions' (above): only a change is set, which is seldom (#3957)
                    if (text === win.runsText) return
                    let r = {}
                    try { r = JSON.parse(text) } catch (e) { return }
                    win.runsText = text
                    const ended = Object.keys(r).some(k => (win.runs[k] || {}).at !== r[k].at || (win.runs[k] || {}).running !== r[k].running)
                    win.runs = r
                    if (ended) { win.load(); win.readThread(); taskRuns.readTrial() }
                }
            }
        }
        Timer { interval: 2000; running: win.reading; repeat: true; triggeredOnStart: true; onTriggered: if (!readRuns.running) readRuns.running = true }
        Timer {
            interval: 3000; repeat: true
            running: win.visible && win.openTask !== null && !!win.openTask.session
            onTriggered: win.readThread()
        }

        Item {
            id: keyRoot
            anchors.fill: parent
            focus: true
            Keys.onPressed: e => {
                if (ask.visible || doneAsk.visible || askNew.shown || duePanel.visible || duePopup.shown || dueMenu.shown || priorityMenu.shown || kindMenu.shown || jumpMenu.shown || taskPage.editing
                    || listEdits.busy || projectMenu.shown || projectLook.visible
                    || taskList.searchBar.typing) return
                if (win.fieldKey(e)) return
                c.moved(e)                     // Tab and the arrows show the keys' frame (AppPointer)
                sheet.pressed(e)
                if (e.accepted) return
                if (taskKeys.press(e)) e.accepted = true
            }

            AppPointer { c: win.look }          // the pointer hides the keys' frame
            // A press outside a message field (a row, the sidebar, the page, the thread, an empty place) takes the keys
            // from it (#3947). Over everything, but passive: the press still goes on to what is under it, after this.
            // A PointHandler, not a TapHandler: a TapHandler up here kept every MouseArea under it from ever getting
            // its click (the × on a pasted picture or an attachment, #3985) and every AppText from selecting with a
            // drag (the thread, the note, Claude's question, #3987); a PointHandler only watches the point
            Item {
                anchors.fill: parent
                z: 100
                PointHandler {
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onActiveChanged: if (active) {
                        taskWindows.pressed(point.scenePosition)
                        taskPage.letGo(point.scenePosition)
                        pmPane.letGo(point.scenePosition)
                    }
                }
                // Back and forward: only those buttons, so nothing under it misses a click it takes
                TapHandler {
                    acceptedButtons: Qt.BackButton | Qt.ForwardButton
                    onTapped: (point, button) => win.stepHistory(button === Qt.BackButton ? -1 : 1)
                }
            }

            Sidebar {
                id: side
                c: win.look
                visible: win.sidebarShown
                width: visible ? (win.width < 900 ? 209 : 249) : 0      // with the kit's line at its right
                anchors.top: parent.top; anchors.bottom: parent.bottom
                sources: win.sources
                current: win.searching ? -1 : win.source
                active: win.pane === "side"
                onPicked: i => { win.keysBack(); win.pickSource(i) }
                onNewList: listEdits.create()
                onSettings: win.openSettings()
                onMenu: (i, anchor) => projectMenu.open(anchor, win.sources[i])
                pins: projectPins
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
                folder: projectMenu.folder
                current: win.keys ? win.current : -1
                active: win.pane === "list"
                marks: markSet
                cut: cutTasks.ids
                onOpened: t => { win.open(t); taskWindows.arm(t) }     // a second click there: its own window
                onPicked: i => { win.keysBack(); win.moveTo(i) }
                onCopyNumber: t => taskEdits.copyNumber(t)
                onMarkDone: t => taskEdits.finish(t)
                onTryIt: (t, anchor) => taskRuns.tryIt(t, anchor)    // Try and Land while it waits to land (#4066)
                onLand: t => taskRuns.land(t)
                onToggleInner: t => innerFold.toggle(t)
                innerOpen: innerFold.open
                landingId: taskRuns.landingId
                mover: reorder
                dragOut: taskDrag
                query: win.query
                kindFilter: win.kindFilter
                onPickFilter: win.pickKindFilter()
                onNewTask: jumpMenu.newTask("")
                onSetFolder: win.askFolder(win.view.id, win.view.name, null)
                onProjectMenu: anchor => projectMenu.open(anchor, win.view)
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
                tasks: win.tasks
                lines: talk.outbox.merged(win.openId, win.lines)
                backTo: win.view.name || ""
                look: win.openTask ? win.looks[win.openTask.list_id] || ({}) : ({})
                toast: toast
                startKind: taskRuns.starting && taskRuns.startId === win.openId ? taskRuns.startKind : ""
                onBack: win.openId = ""
                onCopyNumber: taskEdits.copyNumber(win.openTask)
                onWork: taskRuns.start("do")
                onTerminal: taskRuns.terminal(win.openTask)
                outside: win.openTask ? Status.outside(win.openTask, win.sessions) : null
                onShowOutside: taskRuns.showOutside(win.openTask)
                trial: taskRuns.trial
                onTryIt: taskRuns.tryIt()
                onLand: taskRuns.land(win.openTask)
                landing: taskRuns.landingId === win.openId && win.openId !== ""
                picksAccount: taskRuns.picksAccount
                account: taskRuns.account
                onPickAccount: taskRuns.pickAccount()
                onAsk: win.askAbout(win.openTask)
                onPermit: (allow, chosen) => talk.permit(allow, chosen)
                // Done goes back to the list, the task finished with (Jari, #3885); Open again stays on the page
                onToggleDone: { const t = win.openTask; taskEdits.finish(t, () => { if (t && !t.done) win.openId = "" }) }
                onToggleBox: k => taskEdits.toggleBox(win.openTask, k)
                onOpenNumber: n => win.openNumber(n)
                onOpenTask: t => win.open(t)
                onAddInside: taskEdits.add(win.openTask.id, "", "")
                onMoveInside: (t, where) => taskEdits.moveInside(t, where)
                onSend: text => talk.send(text)
                onEdit: (old, text) => talk.edit(old, text)
                onRetry: line => talk.retry(line)
                onDiscard: line => talk.outbox.discard(win.openId, line)
                onLeaveField: win.keysBack()
                onEditDue: win.editDue(win.openTask)
                onPickDue: anchor => dueMenu.open(anchor, win.openTask)
                onPickPriority: anchor => {
                    const p = win.openTask ? win.openTask.priority || "normal" : "normal"
                    priorityMenu.open(anchor, [{ text: "High", id: "high", glyph: "flag", detail: p === "high" ? "now" : "" },
                                               { text: "Normal", id: "normal", glyph: "minus", detail: p === "normal" ? "now" : "" },
                                               { text: "Low", id: "low", glyph: "arrow-down", detail: p === "low" ? "now" : "" }])
                }
                onPickKind: anchor => kindMenu.pick(anchor, win.openTask ? [win.openTask] : [])
                onLater: taskEdits.later(win.openTask)
                onSaveNote: text => taskEdits.saveNote(win.openTask, text, ok => taskPage.noteSaved(ok))
            }
            DuePanel { id: duePanel; c: win.look; app: win; edits: taskEdits; onVisibleChanged: if (!visible) win.keysBack() }
            // The due and the priority from their own places on a task's page (#3881)
            DuePopup { id: duePopup; c: win.look; edits: taskEdits; onClosed: win.keysBack() }
            JumpMenu { id: jumpMenu; c: win.look; app: win; edits: taskEdits; toast: toast; onClosed: win.keysBack() }
            DueMenu { id: dueMenu; c: win.look; edits: taskEdits; popup: duePopup; today: win.today; onClosed: win.keysBack() }
            AskMenu { id: askMenu; c: win.look; app: win; cli: cli; toast: toast; onClosed: win.keysBack() }
            SettingsPanel { id: settingsPanel; c: win.look; onClosed: win.keysBack(); onEditAsk: win.editAsk() }
            AskEdit {
                id: askEdit
                c: win.look; cli: cli; toast: toast; askMenu: askMenu; editor: askRowEdit
                onClosed: win.keysBack()
            }
            // Over the Ask menu's rows, which get the keys back once it closes
            AskRowEdit { id: askRowEdit; c: win.look; onClosed: askEdit.forceActiveFocus() }
            AppMenu {
                id: priorityMenu
                c: win.look
                title: "Priority"
                menuWidth: 220
                onPicked: item => { if (win.openTask && item.id !== (win.openTask.priority || "normal")) taskEdits.save(win.openTask, { priority: item.id }) }
                onClosed: win.keysBack()
            }
            KindMenu { id: kindMenu; c: win.look; app: win; edits: taskEdits; onClosed: win.keysBack() }
            ListEdits {
                id: listEdits
                c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps; ask: ask
                behind: null
            }
            ProjectLook { id: projectLook; c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps }
            TaskRuns { id: taskRuns; c: win.look; app: win; cli: cli; toast: toast; page: taskPage }
            ProjectPins { id: projectPins; app: win; cli: cli; toast: toast; undos: undoSteps }
            ProjectMenu {
                id: projectMenu
                c: win.look; app: win; cli: cli; toast: toast; ask: ask; listEdits: listEdits; projectLook: projectLook
            }
            KeySheet { id: sheet; c: win.look; groups: taskKeys.groups }
            // The keys come back to the window once a question closes
            // A title or a folder asked for: the kit's question, whose look came from here (#3885). open() as the old Ask's:
            // its hint second, and an empty answer is no answer. Its answer is a button too (#3946): okLabel, Add unless
            // the caller names another (Save)
            AppPrompt {
                id: ask
                c: win.look
                buttons: true
                onClosed: win.keysBack()
                function open(title, hint, initial, then, ok) {
                    ask.okLabel = ok || "Add"
                    ask.ask(title, initial, text => { if (text) then(text) }, -1, hint)
                }
            }
            DoneAsk { id: doneAsk; c: win.look; onVisibleChanged: if (!visible) win.keysBack() }
            // New task's own (TaskEdits.add): its title and due (#3911), ⏎ adds, ⇧⏎ adds and does it (#3922), ⌃⇧⏎ opens it (#4100)
            NewTaskPrompt { id: askNew; c: win.look; edits: taskEdits; today: win.today; toast: toast; onClosed: win.keysBack() }
            AppToast { id: toast; c: win.look }
            TaskWindows { id: taskWindows; anchors.fill: parent; z: 101; app: win; shell: shell }
        }
    }
}
