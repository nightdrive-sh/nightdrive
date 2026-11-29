import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Status.js" as Status

// TasksNew (PLAN.md): the tasks Claude works on. The sidebar picks a view (Needs you, Today, a project, Done), its
// tasks are thick rows (TaskList), and a click opens a task's page (TaskPage): its note and tasks inside, and its
// Claude session's conversation, with Create plan, Do task and Done. The data is the Tasks plugin's (lib/cli.py, the
// same files as the old window's); the sessions are the sessions bar's (topbar/scripts/claude-sessions).
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        title: "TasksNew"
        implicitWidth: 1240
        implicitHeight: 820
        color: c.bg
        onClosed: Qt.quit()

        Look { id: c }
        readonly property QtObject look: c
        Cli { id: cli }

        IpcHandler {
            target: "tasksnew"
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
        }

        // This checkout's own, not ~/.config's: a worktree of a branch runs beside the live desktop
        readonly property string sessionsScript: Quickshell.shellDir + "/../../../config/topbar/scripts/claude-sessions"
        property var tasks: []
        property var lists: []
        property string today: ""
        property var sessions: []
        readonly property var states: {
            const out = {}
            for (const t of tasks) out[t.id] = Status.state(t, sessions)
            return out
        }
        readonly property var sources: Status.sources(tasks, lists, states, today)
        property int source: 1
        readonly property var view: sources[Math.min(source, sources.length - 1)] || ({})
        readonly property var shown: Status.shown(view, tasks, states, today)
        property int current: 0
        property bool keys: false           // the keys have moved in the list: its picked row shows
        property string folder: ""

        // The sidebar gives way in a narrow window (as the old Tasks window's); ⌘B shows or hides it over that
        readonly property int sidebarMin: 640
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.sidebarChoice = !win.sidebarShown }

        // The task whose page is open ("" for the list), and its conversation
        property string openId: ""
        readonly property var openTask: tasks.find(t => t.id === openId) || null
        property var lines: []
        property bool starting: false
        onOpenIdChanged: { lines = []; Qt.callLater(readThread) }

        function load() {
            cli.run(["list", "--json", "--view", "all"], (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                tasks = d.tasks
                lists = d.lists
                today = d.now.slice(0, 10)
                current = Math.max(0, Math.min(current, shown.length - 1))
            })
        }
        function readFolder() {
            if (view.kind !== "list") { folder = ""; return }
            cli.run(["folder", "--json", view.id], d => folder = d ? d.folder : "")
        }
        function readThread() {
            const t = openTask
            if (!t || !t.session) return
            cli.run(["thread", "--json", t.id], d => { if (d && openTask && openTask.id === t.id) lines = d.thread })
        }
        function pickSource(i) { source = i; current = 0; openId = ""; readFolder() }
        function open(t) { openId = t.id }
        function openNumber(n) {
            const t = tasks.find(x => x.number === n)
            if (t) open(t); else toast.show("No task #" + n + " here.")
        }

        // Create plan and Do task: a session in a terminal (work.start). A project without a folder asks for one first.
        function start(kind) {
            const t = openTask
            if (!t) return
            const st = states[t.id] || {}
            if (kind === "do" && st.address) {
                Quickshell.execDetached(["hyprctl", "dispatch", `hl.dsp.focus({window="address:${st.address}"})`])
                return
            }
            starting = true
            cli.run(["start", "--json"].concat(kind === "plan" ? ["--plan"] : []).concat([t.id]), (d, err) => {
                starting = false
                if (d) { toast.show((d.resumed ? "Continuing" : kind === "plan" ? "Planning" : "Starting") + " #" + d.number + " in a terminal"); load(); return }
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
        function toggleDone() {
            const t = openTask
            if (!t) return
            cli.run([t.done ? "undone" : "done", "--json", t.id], (d, err) => {
                if (!d) { toast.show(err, { danger: true }); return }
                toast.show((t.done ? "Opened #" : "Done: #") + (t.number || ""))
                load()
            })
        }
        // The K-th checkbox of the note, as Markdown.js counts them (list items, not inside code)
        function toggleBox(k) {
            const t = openTask
            let n = -1, code = false
            const note = t.note.split("\n").map(l => {
                if (/^\s*```/.test(l)) code = !code
                if (code) return l
                const m = l.match(/^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\](\s+.*)$/)
                if (!m || ++n !== k) return l
                return m[1] + (m[2] === " " ? "[x]" : "[ ]") + m[3]
            }).join("\n")
            cli.run(["edit", "--json", "--note-file", "-", t.id], (d, err) => d ? load() : toast.show(err, { danger: true }), note)
        }
        function addTask(parentId, listId) {
            ask.open(parentId ? "A task inside #" + (openTask.number || "") : "New task in " + view.name, "", "", title =>
                cli.run(["add", "--json"].concat(parentId ? ["--parent", parentId] : ["--list", listId]).concat(["--", title]),
                        (d, err) => { if (d) { toast.show("Added #" + d.number); load() } else toast.show(err, { danger: true }) }))
        }
        function send(text) {
            const t = openTask, st = states[t.id] || {}
            cli.run(["say", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", t.id, text]),
                    (d, err) => { if (d) { readThread(); load() } else toast.show(err, { danger: true }) })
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
        Timer {
            interval: 3000; repeat: true
            running: win.openTask !== null && !!win.openTask.session
            onTriggered: win.readThread()
        }

        Item {
            anchors.fill: parent
            focus: true
            Keys.onPressed: e => {
                if (ask.visible) return
                if (win.openId) {
                    if (e.key === Qt.Key_Escape) { win.openId = ""; e.accepted = true }
                    return
                }
                const n = win.shown.length
                win.keys = true
                if (e.key === Qt.Key_Down || e.key === Qt.Key_J) win.current = Math.min(n - 1, win.current + 1)
                else if (e.key === Qt.Key_Up || e.key === Qt.Key_K) win.current = Math.max(0, win.current - 1)
                else if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && n) win.open(win.shown[win.current])
                else if (e.key === Qt.Key_N && win.view.kind === "list") win.addTask("", win.view.id)
                else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_9 && e.key - Qt.Key_1 < win.sources.length) win.pickSource(e.key - Qt.Key_1)
                else return
                e.accepted = true
            }

            Sidebar {
                id: side
                c: win.look
                visible: win.sidebarShown
                width: visible ? (win.width < 900 ? 208 : 248) : 0
                anchors.top: parent.top; anchors.bottom: parent.bottom
                sources: win.sources
                current: win.source
                onPicked: i => win.pickSource(i)
            }
            Rectangle { visible: side.visible; anchors.left: side.right; width: 1; height: parent.height; color: c.divider }

            TaskList {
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
                onNewTask: win.addTask("", win.view.id)
                onSetFolder: win.askFolder(win.view.id, win.view.name, null)
            }
            TaskPage {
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
                onToggleDone: win.toggleDone()
                onToggleBox: k => win.toggleBox(k)
                onOpenNumber: n => win.openNumber(n)
                onOpenTask: t => win.open(t)
                onAddInside: win.addTask(win.openTask.id, "")
                onSend: text => win.send(text)
            }
            Ask { id: ask; c: win.look; anchors.fill: parent }
            AppToast { id: toast; c: win.look }
        }
    }
}
