import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Nest.js" as Nest
import "Status.js" as Status

// Tasks (PLAN.md): the tasks Claude works on. The sidebar picks a view (Needs you, Today, a project, Done), its
// tasks are thick rows (TaskList), and a click opens a task's page (TaskPage): its note and tasks inside, and its
// Claude session's conversation, with Do task, Ask (Create plan first, AskMenu) and Done. The data is the Tasks plugin's (lib/cli.py, the
// same files as the old window's); the sessions are the sessions bar's (topbar/scripts/claude-sessions).
ShellRoot {
    id: shell
    // The view, the open task and what is written come back after Quickshell's reload on save (#4011). Out here, at
    // the top: its PersistentProperties inside the window wasn't matched to the old one, and came back empty
    ViewKeep { id: viewKeep; app: win; history: history; page: taskPage; pm: pmPane; windows: taskWindows
               sending: talk.outbox; toast: toast }
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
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
        onVisibleChanged: {
            if (visible && opened) { unpick(); load(); reads.sessions(); pollRuns(); readThread() }
            else if (!visible) taskPage.flush()      // what was written in the note saved now (#5003)
        }

        // Compact under 900 (a quarter of the screen is ~740): less room around the sidebar and the pages (#3881)
        Look { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Cli { id: cli }
        Cli { id: listCli }                 // the lists' own, not behind a change on its way (Reads, #4642)
        readonly property string helper: cli.helper
        // A task's changes (title, note, due, priority, Later, done, trash) and their ⌘Z, as the old window's (#3874)
        UndoSteps { id: undoSteps; app: win; cli: cli; toast: toast }
        TaskEdits { id: taskEdits; app: win; cli: cli; toast: toast; undos: undoSteps; ask: panels.askText; askNew: panels.askNew; confirm: panels.confirm }
        readonly property var edits: taskEdits
        readonly property var undos: undoSteps
        readonly property var mover: reorder
        readonly property var listOps: listEdits
        readonly property var work: taskRuns
        readonly property var jumper: jumpMenu
        readonly property var dropper: textDrop        // TasksIpc's dropText
        // A new task from an Inbox message (#3955): the message read, and its #N given back
        InboxDraft { id: inboxDraft; toast: toast }
        // The projects' actions, their builds too (#4393): read again with the tasks, so a landing counts at once
        // Read when the tasks change, once: load() leaves it to this (#4769). Hidden, not polled (Actions.active)
        Actions { id: actions; app: win; cli: actionCli; toast: toast; active: win.reading }
        Cli { id: actionCli }
        onTasksChanged: if (reading) readActions()
        function readActions() { actions.load() }
        function openActions() { if (view.kind === "list" && !openTask) taskList.openActions() }
        readonly property var inbox: inboxDraft
        readonly property var pinner: projectPins
        readonly property var projects: projectMenu
        TasksIpc { app: win }
        // A menu, panel or question over the window: the keys are its, and dictation leaves the fields alone
        readonly property bool overlaid: panels.overlaid || dueMenu.shown || priorityMenu.shown || kindMenu.shown || jumpMenu.shown
            || projectMenu.shown
        // One of those or another panel
        readonly property bool panelled: overlaid || panels.any || askMenu.shown || listEdits.busy
        // Whether the window's keys wait: a panel, the note and the search's field have their own (TaskKeys)
        readonly property bool keysAway: panelled || taskPage.writing || taskList.searchBar.typing
        // What opens by itself (an action's result, #5050) waits while a panel or the key sheet is open, something is
        // being written (words in the field with the keys) or dragged
        function covered() { return panelled || sheet.shown }
        function occupied() {
            const f = keyRoot.Window.activeFocusItem
            return covered() || dragging || taskPage.writing
                || !!f && f !== keyRoot && f.readOnly === false && typeof f.text === "string" && f.text !== ""
        }
        readonly property var actionPanel: panels.action      // TasksIpc's actionEnded and actionResult
        // Dictation with no field in use (#4221): the open task's Claude when it has a session, else the project's manager
        // on show. Its words are typed into the field and wait there: Enter sends them
        AppDictation {
            ipc: true
            more: taskWindows.windows.map(w => w.dictation)
            pick: () => {
                if (win.overlaid || listEdits.busy) return ""
                if (win.openTask) {
                    if (!win.openTask.session || !taskPage.visible) return ""
                    taskPage.focusMessage(); return "task"
                }
                if (pmPane.visible) { pmPane.focusField(); return "pm" }
                return ""
            }
        }

        property var tasks: []
        property double tasksAt: 0      // when the read they came with began, ms (Reads): what was added since isn't in them
        property var lists: []
        property string today: ""
        // cli.py's "YYYY-MM-DDTHH:MM": a task moved later leaves Needs you till then. The minute something last changed or
        // came due, not the clock (Reads, #5776)
        property string now: ""
        property var sessions: []
        property var runs: ({})                 // the turns run inside Tasks (cli.py runs: runs.py), by session
        readonly property var states: {
            const out = {}, counts = Status.innerCounts(tasks)
            const held = taskRuns.pending       // a start just pressed shows at once (#4356)
            for (const t of tasks) out[t.id] = Status.pending(Status.state(t, sessions, runs, counts, now), held[t.id])
            return out
        }
        readonly property var sources: Status.sources(tasks, lists, states, today, now, projectPins.fold, quickData.rows.length)
        QuickData { id: quickData; cli: cli; undos: undoSteps; now: win.now; held: win.dragging }
        readonly property var quick: quickData
        readonly property var archive: taskList.archive     // Archived's page (#5910): TaskKeys
        // Each project's icon and colour by its id, for the rows and a task's page (#3882)
        readonly property var looks: { const m = {}; for (const l of lists) m[l.id] = { icon: l.icon, color: l.color }; return m }
        property int source: 2                  // Today (Status.sources) until the first read picks
        property bool opened: false             // the first read has picked where the window opens
        property bool whole: false              // every task is read: the first rows are the open ones' (Reads.start, #6050)
        property bool loadFailed: false         // the first read failed: its toast says why, the list stops loading
        // The search shows in place of the view picked, which comes back when it ends (SearchBar)
        property bool searching: false
        property string query: ""
        readonly property var view: searching ? { kind: "search", name: "Search", query: query }
                                              : sources[Math.min(source, sources.length - 1)] || ({})
        // A move's rows before the files say so (Reorder): the next read puts the files' own back
        property var arranged: null
        // f shows one type's tasks only (KindMenu, #3898), in every view and the search
        readonly property string kindFilter: kindMenu.filter
        // Needs you's rows keep their places while it stays open (Status.keepPlaces, #4195): Land's Done comes where
        // Land was. kept: the ids as last shown, and the view they were shown in; another view lets them go
        property var kept: ({ key: "", ids: [] })
        readonly property var viewRows: {
            const rows = Status.shown(view, tasks, states, today, now, lists)
            return view.kind === "needs" && kept.key === viewKey ? Status.keepPlaces(rows, kept.ids) : rows
        }
        // After the change, not in it: set there, viewRows would be worked out again inside its own change (a binding
        // loop). And only when the ids change, else each new list would set it again, and so on
        onViewRowsChanged: Qt.callLater(keepRows)
        function keepRows() {
            const ids = view.kind === "needs" ? viewRows.map(t => t.id) : []
            const key = ids.length ? viewKey : ""
            if (key !== kept.key || ids.join("\n") !== kept.ids.join("\n")) kept = { key: key, ids: ids }
        }
        // A task's open inner tasks under it, open from its count (Nest.nest, InnerFold, #4120, #4175)
        readonly property var shown: arranged || Nest.nest(viewRows
                                                   .filter(t => !kindFilter || t.kind === kindFilter), view, tasks, innerFold.open)
        InnerFold { id: innerFold; app: win }
        readonly property var inners: innerFold     // TaskKeys' Space
        function arrange(rows, index) { arranged = rows; current = index; keys = true }
        // The list's picked row, -1 for none: a view comes with none, and the first ↓ ↑ j k or a click picks one
        // (#4156). The first row picked at once looked like the keys' place before any key was pressed
        property int current: -1
        property string pickedId: ""        // its task, which it stays on when the rows change (ListKeys.repick, #4766)
        onCurrentChanged: listKeys.notePicked()
        function repick(id, at) { listKeys.repick(id, at) }
        function dueLeaves(ts) { listKeys.dueLeaves(ts) }     // a due about to change: the list stays put (#4939)
        property bool keys: false           // the keys have moved in the list: its picked row shows
        function unpick() { current = -1; keys = false }
        // Several tasks marked at once (Marks, #3928): another view drops them, a read the ones gone from it
        Marks { id: markSet; app: win }
        readonly property var marks: markSet
        // x and p: tasks cut, to move into a project or inside a task (#4125)
        CutTasks { id: cutTasks; app: win; edits: taskEdits; toast: toast }
        readonly property var clip: cutTasks
        readonly property string viewKey: (view.kind || "") + ":" + (view.id || "")
        onViewKeyChanged: { markSet.clear(); quickData.current = -1; Qt.callLater(history.note) }
        onQueryChanged: Qt.callLater(history.note)
        // The mouse's back and forward buttons (#3976): the places the window has been, as a browser's
        History { id: history; app: win; onMoved: viewKeep.savePlaces() }
        readonly property var places: history          // TasksIpc's step
        // Not while a field with words in it has the keys (⌥← moves in it), nor while the note is being changed. What is
        // written stays with its task or project either way (ClaudeThread.drafts, TaskPage.noteDrafts, #4764)
        readonly property bool canStep: {
            if (taskPage.writing) return false
            const f = keyRoot.Window.activeFocusItem
            return !(f && typeof f.text === "string" && f.text.length && !taskList.searchBar.typing)
        }
        function stepHistory(d) {
            if (!canStep) return
            if (d < 0) history.back(); else history.forward()
        }
        onShownChanged: { markSet.prune(); repick(pickedId, current) }

        // The sidebar gives way in a narrow window (as the old Tasks window's). There ⌘B, h, the list's sidebar button
        // or the 1–9 keys' views open it in the list's place, the window's whole width, as Inbox's one pane (#4191): a
        // click on a view, ⏎ l or Esc bring the list back. Wide, ⌘B hides or shows it beside the list (sidebarChoice).
        readonly property int sidebarMin: 640
        readonly property bool narrow: width < sidebarMin
        property var sidebarChoice: null
        property bool sideOpen: false           // narrow: the sidebar in the list's place
        readonly property bool sidebarShown: narrow ? sideOpen : sidebarChoice !== null ? sidebarChoice : true
        readonly property bool sideOnly: narrow && sideOpen
        onNarrowChanged: sideOpen = false
        // Open, the keys go to it (j k pick a view at once); back in the list, it gives way again
        onSideOpenChanged: pane = sideOpen ? "side" : "list"
        onPaneChanged: if (pane === "list" && sideOnly) sideOpen = false
        function toggleSidebar() { if (narrow) sideOpen = !sideOpen; else { sidebarChoice = !sidebarShown; if (!sidebarShown && pane === "side") toList() } }
        function showSidebar() { if (narrow) sideOpen = true; else sidebarChoice = true }

        // A project's manager beside its tasks (PmPane, #3886): wide, a column at the right; narrow, in the list's place
        // when asked for, under the project's head (#4402). ⇧M and its toggle at the head's right end (#4400) show or hide
        // it (pmChoice; null: as wide); the pane has no ✕ of its own (Jari, #4402)
        // Measured with the sidebar's full width, as its narrowing (sideTight) follows from pmShown
        readonly property int sideFull: sidebarShown ? (width < 900 ? 209 : 249) : 0
        readonly property bool pmRoom: width - sideFull >= 980
        property bool pmWide: false             // pmRoom, once pmKept is set for it
        property var pmChoice: null
        // Narrowed, the side in use stays (#6339): the project whose manager was being written to, "" for the list, whatever
        // pmChoice says, until the window is wide again or the user shows or hides the manager (choosePm). null: not so.
        // Set before pmWide, so the field never hides in between and loses the keys
        property var pmKept: null
        onPmRoomChanged: fitPm()
        function fitPm() {
            if (pmWide && !pmRoom) pmKept = pmShown && pmPane.inUse ? view.id : ""
            pmWide = pmRoom
            if (pmRoom) pmKept = null
        }
        function choosePm(on) { pmChoice = on; pmKept = null }
        // Narrow, the list in the manager's place: a drag has a place for it (TextDrop, #6349). Held there, the manager
        // comes forward as if it had been in use (pmKept, this project's alone), and goes again with the drag unless
        // something was let go on it
        readonly property bool pmAway: view.kind === "list" && !openTask && !sideOnly && !pmWide && !pmShown
        property var pmPeek: null               // { kept }: pmKept before the drag
        function peekPm() { if (!pmAway) return; if (!pmPeek) pmPeek = { kept: pmKept }; pmKept = view.id }
        function endPeek(stays) { const was = pmPeek; pmPeek = null; if (was && !stays && !pmWide) pmKept = was.kept }
        readonly property bool pmShown: view.kind === "list" && !openTask
                                        && (pmKept !== null ? pmKept === view.id : pmChoice !== null ? pmChoice : pmWide)
        // Half a screen (~1260) left the manager ~440 px: there the sidebar takes its compact width and the manager
        // at least ~520, which the list gives up (#4173)
        readonly property bool sideTight: pmShown && pmWide && width < 1400
        function togglePm() { choosePm(!pmShown) }
        // The manager beside the list, not in its place: ↓ past the last task goes on to it (TaskKeys, #5397)
        readonly property bool pmBeside: pmShown && pmWide && !sideOnly
        function focusPm() { if (view.kind !== "list") return; choosePm(true); Qt.callLater(pmPane.focusForward) }
        // ⌘J, as in every app with a Claude beside its work (#5131): a toggle (#5509). Shown, the manager hides and the
        // keys go back to the list, wherever they were; hidden, it shows with them in its field. On a task's page, its
        // Note / Claude switch (TaskPage.turnClaude)
        function turnPm() {
            if (openTask) { pane = "list"; if (!covered() && taskPage.visible && taskPage.turnClaude()) keysBack(); return }   // #5591
            if (view.kind !== "list" || covered()) return
            if (pmShown) { choosePm(false); keysBack() } else focusPm()
        }
        function startPm() { if (view.kind !== "list") return; choosePm(true); pmPane.startKey() }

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
        // Its thread's first read not come yet: a turning mark (PageReads)
        property string readingId: ""
        onOpenIdChanged: { if (openId) pane = "list"; Qt.callLater(history.note); pageReads.opened() }
        // Its conversation, read while its session works, and its reply marked read
        PageReads { id: pageReads; app: win; cli: cli; threads: threads; talk: talk; runs: taskRuns; front: win.inFront }

        readonly property bool inFront: keyRoot.Window.active      // ViewKeep's front (#4176)

        // What is read and when: every list, the sessions and the runs (Reads, #4197)
        Reads {
            id: reads
            app: win; listCli: listCli; toast: toast; viewKeep: viewKeep; reorder: reorder; runs: taskRuns
        }
        // A row, a project or a task inside is dragged, here or in a task's own window: what is read waits (Reads.held)
        readonly property bool dragging: taskDrag.held || reorder.dragging || side.dragging || taskPage.dragging
                                         || taskWindows.windows.some(w => w.dragging)
        function load() { reads.load() }        // the actions are read as the tasks change (onTasksChanged)
        function patchTasks(to) { return reads.patch(to) }   // shown before its command returns (#4219)
        function settled(shown, ok) { reads.settle(shown, ok) }
        function readThread() { pageReads.readThread() }
        function keepList(id) { reads.keptList = id }
        function pickSource(i) {
            const row = sources[i]
            if (row && row.kind === "more") { projectPins.toggle(); return }      // More folds or unfolds (#3908)
            const moved = row ? projectPins.picked(row) : -1
            // Not with the view (onViewKeyChanged): one brought back there moves its row, the view another's for a moment
            taskList.archive.current = -1
            endSearch(); source = moved >= 0 ? moved : i; unpick(); openId = ""; projectMenu.readFolder()
        }
        // The view on show picked again where its row is now, found by its kind and project (a project unpinned
        // meanwhile stays under a closed More); its index, -1 if it is gone
        function refind(row) {
            const at = () => sources.findIndex(s => s.kind === row.kind && (s.id || "") === (row.id || ""))
            let i = at()
            if (i < 0 && row.kind === "list" && lists.some(l => l.id === row.id)) { projectPins.keep = row.id; i = at() }
            if (i < 0 && row.kind === "archived" && lists.some(l => l.archived)) { projectPins.keep = Status.KEEP_ARCHIVED; i = at() }
            // The last archived project brought back took Archived's row with it (#5910): Today, not the row now there
            if (i < 0 && row.kind === "archived") i = sources.findIndex(s => s.kind === "today")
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
        function whenRead(f) { if (whole) f(); else waiting = f }
        function afterFirstRead() { history.note(); if (!whole) return; const f = waiting; waiting = null; if (f) f() }
        function openNumber(n) {
            const t = tasks.find(x => x.number === n)
            if (!t) { toast.show("No task #" + n + " here."); return }
            // From outside the list (the session bar, a notification, Inbox, a #N clicked): the task's own project
            // in the sidebar first, so back leads to its list and not to the project shown before (#4833)
            if (t.list_id && !(view.kind === "list" && view.id === t.list_id)) projectPins.show(t.list_id)
            open(t)
        }

        function sideMenu(i) { side.openMenu(i) }       // TasksIpc projectMenu
        function askFolder(listId, name, then, why) { projectMenu.askFolder(listId, name, then, why) }
        // The keys' work (TaskKeys.qml): the picked row, moving in the list and the sidebar, the menus a key opens
        // (ListKeys, #4159)
        property string pane: "list"            // where the keys are: the list or the sidebar (Tab)
        ListKeys {
            id: listKeys; app: win; look: c; list: taskList; page: taskPage; keyRoot: keyRoot
            dueMenu: dueMenu; panels: panels; kindMenu: kindMenu; askMenu: askMenu
        }
        function picked() { return listKeys.picked() }
        function move(n) { listKeys.move(n) }
        function moveTo(i) { listKeys.moveTo(i) }
        function switchPane() { listKeys.switchPane() }
        function toList() { listKeys.toList() }
        function sideMove(n) { listKeys.sideMove(n) }
        function focusMessage() { pane = "list"; taskPage.focusMessage() }
        function editQueued() { return openTask ? taskPage.editQueued() : "" }
        // ⌘End (#4948): the open page's conversation, else the project manager's beside the list, to its newest line
        function threadToEnd() {
            if (openTask) taskPage.threadToEnd()
            else if (pmShown) pmPane.threadToEnd()
            else return false
            return true
        }
        function dropOnPage(paths) { return openTask ? taskPage.dropFiles(paths) : false }
        function editNote(t) { listKeys.editNote(t) }
        function editDue(t) { listKeys.editDue(t) }
        function editDueAll(t) { listKeys.editDueAll(t) }
        function pickKind(t) { listKeys.pickKind(t) }
        function pickKindFilter() { listKeys.pickKindFilter() }
        function setKindFilter(k) { listKeys.setKindFilter(k) }
        function askAbout(t) { listKeys.askAbout(t) }
        // ⌘,, the sidebar's gear, `tasks settings` (SettingsPanel, #3930)
        function openSettings() { panels.openSettings() }
        // The Ask menu's Edit… (AskEdit, #3980): its rows, Create plan and the questions
        function editAsk(row) { panels.editAsk(row) }
        function started() { load(); pollRuns() }     // a turn begun: its state read soon
        function pollRuns() { reads.pollRuns() }
        function takeUnsaved(w) { viewKeep.take(w) }      // a task's own window closed with a message not sent (#5048)
        function keysBack() { listKeys.keysBack() }
        // What is written on the open task's page and the question card's answers, shown in its thread at once (#3926)
        TaskTalk {
            id: talk
            app: win; cli: cli; toast: toast
            onSent: { win.readThread(); win.load(); win.pollRuns() }
            onAnswered: win.pollRuns()
        }

        Component.onCompleted: { reads.start(); load(); projectMenu.readFolder(); reads.sessions(); fitPm() }

        Item {
            id: keyRoot
            anchors.fill: parent
            focus: true
            TaskKeys { id: taskKeys; win: win; c: win.look; list: keyRoot; sheet: sheet; taskPage: taskPage; toast: toast }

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
                        // A page beside the sidebar's keys (Tab): a press on it takes them, or d would remove the project
                        if (win.openTask && taskPage.visible && point.scenePosition.x >= taskPage.x) win.pane = "list"
                        taskPage.letGo(point.scenePosition)
                        pmPane.letGo(point.scenePosition)
                    } else Qt.callLater(() => taskDrag.lost(reorder))       // after the row's own drop
                }
                // The mouse's back and forward buttons, and two fingers sideways: the history, as ⌥← ⌥→ (the kit's, #4947, #6210)
                AppMouseNav {
                    enabled: !win.covered()
                    canBack: win.canStep && history.canBack; canForward: win.canStep && history.canForward
                    onBack: win.stepHistory(-1); onForward: win.stepHistory(1)
                }
            }

            Sidebar {
                id: side
                c: win.look
                visible: win.sidebarShown
                width: win.sideOnly ? parent.width : win.sideTight ? 209 : win.sideFull      // with the kit's line at its right
                alone: win.sideOnly
                onHide: win.sideOpen = false
                anchors.top: parent.top; anchors.bottom: parent.bottom
                sources: win.sources
                current: win.searching || !win.opened ? -1 : win.source     // Today is only a placeholder before the first read (#4379)
                active: win.pane === "side"
                // Narrow, a view picked brings the list back (More only folds or unfolds its projects)
                onPicked: i => {
                    const more = (win.sources[i] || {}).kind === "more"
                    win.keysBack(); win.pickSource(i)
                    if (win.sideOnly && !more) win.sideOpen = false
                }
                onNewList: listEdits.create()
                onSettings: win.openSettings()
                onMenu: (i, anchor) => projectMenu.open(anchor, win.sources[i])
                pins: projectPins
            }

            TaskList {
                id: taskList
                anchors.left: side.right
                // The whole width (#4400): its header's buttons over the manager's column, its list ending before it
                anchors.right: parent.right
                pmReserve: win.pmShown && win.pmWide ? parent.width - pmPane.x : 0
                anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: !win.openTask && !win.sideOnly
                headOnly: win.pmShown && !win.pmWide
                sidebarHidden: !win.sidebarShown
                onShowSidebar: win.showSidebar()
                c: win.look
                view: win.view
                loading: !win.loadFailed && !(win.view.kind === "done" || win.searching ? win.whole : win.opened)     // #4379: no empty state before the first read
                pmOn: win.pmShown
                actions: win.view.kind === "list" ? actions.forList(win.view.id).map(actions.stand) : []
                onActionsMenu: anchor => panels.action.open(anchor)
                onTogglePm: win.togglePm()
                tasks: win.shown
                quick: quickData
                archived: Status.archivedRows(win.lists, win.tasks)
                onOpenProject: id => { win.keysBack(); projectPins.show(id) }
                onUnarchive: row => projectPins.archive(row, false)
                onArchivedMenu: (row, anchor) => projectMenu.open(anchor, row)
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
                onOpenNumber: n => win.openNumber(n)
                onMarkDone: t => taskEdits.finish(t)
                onSeen: t => taskEdits.acknowledge(t)            // Seen (#4941)
                nowText: win.now
                onTryIt: (t, anchor) => taskRuns.tryIt(t, anchor)    // Try and Land while it waits to land (#4066)
                onLand: (t, repo) => taskRuns.land(t, repo)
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
            PmLater {
                id: pmPane
                wanted: visible
                visible: win.pmShown && !win.sideOnly
                anchors.right: parent.right; anchors.rightMargin: pmMargin
                // Under the project's head and its buttons (#4400), its title level with the list's first heading (Jari,
                // #4402: the title stands 19 px lower in the pane than the heading's letters in the list); narrow, in the
                // list's place under the head, which keeps its toggle
                anchors.top: parent.top; anchors.topMargin: taskList.listTop - 19
                anchors.bottom: parent.bottom; anchors.bottomMargin: 24
                // Wide: as wide as a task page's Claude pane (TaskPage's leftWidth: half the room beside the sidebar
                // less its sides and the 36 px gap), the same margin at the right (Jari, #5585: before, a little under
                // half). The pane keeps at least 520 px in a tight window (#4173) and the list pmListMin, which
                // pmWide's threshold already leaves. Narrow: the list's place
                width: win.pmWide ? Math.round(Math.min(Math.max((parent.width - side.width - 2 * pmMargin - 36) / 2, 520),
                                                        parent.width - side.width - pmListMin - pmMargin))
                                  : parent.width - side.width - 1 - 2 * pmMargin
                readonly property real pmMargin: win.look.pad + 16
                readonly property int pmListMin: 400
                given: () => ({ c: win.look, app: win, cli: cli, toast: toast, view: Qt.binding(() => win.view) })
                onCame: item => {
                    item.changed.connect(() => { win.load(); win.pollRuns() })
                    item.undoAdded.connect(sids => undoSteps.undo({ sid: sids[0], sids: sids }))
                }
            }
            // A task dragged out of the window, as a line Claude reads it by (TaskDrag.qml, #3881)
            TaskDrag { id: taskDrag; c: win.look; sidebar: side; marks: markSet; mover: cutTasks }
            // Text, links or files dragged in, a mail from Mail's list: New task with it on the list or a project in
            // the sidebar, the PM's message on its pane (TextDrop.qml, #4274, #4290). Under the page, whose own drop
            // places (files, its Claude field) come first; its frame over all
            TextDrop {
                id: textDrop
                c: win.look; app: win; sidebar: side; jump: jumpMenu; askNew: panels.askNew; ownDrag: taskDrag; pm: pmPane
                list: taskList
                frameParent: keyRoot
            }
            Reorder { id: reorder; view: taskList.listView; app: win; cli: cli; toast: toast; undos: undoSteps; c: win.look }
            PageLater {
                id: taskPage
                wanted: win.openTask !== null
                anchors.left: side.right
                anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                visible: win.openTask !== null && !win.sideOnly
                given: () => ({ c: win.look, app: win, toast: toast, edits: taskEdits, runs: taskRuns, talk: talk, undos: undoSteps,
                                dueMenu: dueMenu, kindMenu: kindMenu, priorityMenu: priorityMenu,
                                backTo: Qt.binding(() => win.view.name || ""),
                                // Done goes back to the list, the task finished with (Jari, #3885); Open again stays on the page
                                finished: () => { win.openId = "" } })
                onCame: item => item.back.connect(() => { win.openId = "" })
            }
            Panels {
                id: panels
                app: win; under: keyRoot
                edits: taskEdits; undos: undoSteps; cli: cli; actionCli: actionCli; actions: actions; askMenu: askMenu; toast: toast
            }
            JumpMenu { id: jumpMenu; c: win.look; app: win; edits: taskEdits; toast: toast }
            DueMenu { id: dueMenu; c: win.look; edits: taskEdits; popup: panels.duePopup; today: win.today; onClosed: win.keysBack() }
            AskMenu { id: askMenu; c: win.look; app: win; cli: cli; toast: toast; onClosed: win.keysBack() }
            PriorityMenu { id: priorityMenu; c: win.look; app: win; edits: taskEdits }
            KindMenu { id: kindMenu; c: win.look; app: win; edits: taskEdits; onClosed: win.keysBack() }
            ListEdits {
                id: listEdits
                c: win.look; app: win; cli: cli; toast: toast; undos: undoSteps; ask: panels.askText
                behind: null
            }
            TaskRuns { id: taskRuns; c: win.look; app: win; cli: cli; toast: toast; page: taskPage }
            ProjectPins { id: projectPins; app: win; cli: cli; toast: toast; undos: undoSteps; slide: side.slide }
            ProjectMenu {
                id: projectMenu
                c: win.look; app: win; cli: cli; toast: toast; ask: panels.askText; listEdits: listEdits; projectLook: panels.projectLook
                onAccountSet: listId => {
                    if (listId === pmPane.listId) pmPane.accountSet()
                    if (win.openTask && win.openTask.list_id === listId) taskRuns.readAccount()
                }
            }
            KeySheet {
                id: sheet; z: 0.1
                c: win.look
                // Its rows are read the first time it shows
                onShownChanged: if (shown && !groups.length) groups = Qt.createComponent("KeyHelp.qml").createObject(sheet).groups
            }
            AppToast { id: toast; c: win.look }
            TaskWindows { id: taskWindows; anchors.fill: parent; z: 101; app: win; shell: shell }
        }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
