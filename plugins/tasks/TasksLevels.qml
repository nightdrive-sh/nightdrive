import QtQuick
import Quickshell
import qs

// Tasks' part of the launcher (plugin-parts lists it while the plugin is on), #4057: a new task from anywhere. Tasks at
// the launcher's root, Hyper Space (bindings.lua) and the top bar menu's Add task open it with the field selected: what is
// typed is the task, ⏎ adds it (the field is ready for the next), ⇧⏎ adds it and starts Do task, as the window's New
// task does. Project and Due under it pick where it goes and when (today unless changed, as in the window); the project
// last added to is kept for the next time (STATE_FILE). Then today's tasks (⏎ opens one in Tasks) and Open Tasks.
// Everything is `tasks …` as it is: nothing is worked out here. Launcher.qml asks it like its own level files.
Item {
    id: t
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    readonly property int shown: 8            // today's tasks listed; the rest are in the window
    readonly property var dues: [{ key: "today", label: "Today", glyph: "calendar" },
                                 { key: "tomorrow", label: "Tomorrow", glyph: "calendar-plus" },
                                 { key: "", label: "No due", glyph: "calendar-off" }]
    // The plugin's command by its path: ~/.local/bin may not be in Quickshell's PATH. bin/tasks, not lib/cli.py: an
    // open window shows the change at once (its `change`)
    readonly property string app: Qt.resolvedUrl("bin/tasks").toString().replace(/^file:\/\//, "")
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                       + "/nightdrive/tasks"

    property var projects: []      // tasks lists --json: the pinned first, in their order, then the rest; no archived
    property string listId: ""
    property int due: 0            // index in dues
    property string draft: ""      // typed in the field and left for another row (commitField): added from there
    property var today: []
    property var added: null       // the last task added here, to open it
    property string error: ""
    property bool busy: false

    readonly property var project: projects.find(p => p.id === listId) || null

    // A row at the launcher's root, found by the root search too
    readonly property var rootItems: [{ kind: "nav", name: "Tasks", glyph: "list-checks", target: "tasks",
                                        extra: "new task add todo to-do reminder" }]
    readonly property var levels: ["tasks", "tasksproject", "tasksdue"]
    readonly property var inputs: ["tasks"]   // its field: ⌘⇧V pastes into it
    readonly property var titles: ({ tasks: "Tasks", tasksproject: "Tasks › Project", tasksdue: "Tasks › Due" })
    readonly property var parents: ({ tasks: "root", tasksproject: "tasks", tasksdue: "tasks" })

    function footer(level) {
        if (level === "tasks") return "Enter: add the task · Shift+Enter: add and do"
        return "Enter: pick"
    }
    function opened() { added = null; draft = ""; error = "" }   // a fresh form each time the launcher opens
    function entered(level) {
        // Project and Due open on the one picked now, as Settings' choices do
        if (level !== "tasks") { Qt.callLater(() => launcher.selectWhere(r => r.trailGlyph === "check")); return }
        error = ""
        // Back on the field, from Project or Due too: what is typed next is the task (typed on another row, the
        // launcher's search took its first key) and ⏎ adds it
        Qt.callLater(() => launcher.selectFirst())
        lists.running = true; todayProc.running = true
    }

    function items(level, q) {
        const l = launcher
        if (level === "tasks") {
            const rows = [{ kind: "taskfield", field: true, name: "New task", glyph: "plus", summary: draft,
                            placeholder: "What to do" },
                          { kind: "nav", name: "Project", glyph: project && project.icon || "folder", target: "tasksproject",
                            summary: project ? project.name : "–" },
                          { kind: "nav", name: "Due", glyph: dues[due].glyph, target: "tasksdue", summary: dues[due].label }]
            if (busy) rows.push({ kind: "hint", name: "Adding…" })
            if (error) rows.push({ kind: "note", name: error })
            if (added) rows.push({ kind: "taskopen", number: added.number, name: "Added #" + added.number + " " + added.title,
                                   glyph: "check", summary: added.list })
            if (today.length) {
                rows.push({ kind: "header", name: "Today" })
                today.forEach(x => rows.push({ kind: "taskopen", number: x.number, name: x.title,
                                               glyph: x.overdue ? "calendar-clock" : "circle", summary: x.list }))
            }
            rows.push({ kind: "tasksapp", name: "Open Tasks", glyph: "list-checks" })
            return rows
        }
        if (level === "tasksproject") {
            if (!projects.length) return l.hint("No projects yet: the first task makes one")
            return projects.map(p => ({ kind: "taskproject", id: p.id, name: p.name, glyph: p.icon || "folder",
                                        summary: p.open + " open", trailGlyph: p.id === listId ? "check" : undefined }))
        }
        if (level === "tasksdue")
            return dues.map((d, i) => ({ kind: "taskdue", index: i, name: d.label, glyph: d.glyph,
                                         trailGlyph: i === due ? "check" : undefined }))
        return []
    }

    function activate(it) {
        const l = launcher
        if (it.kind === "taskfield") { add(false); return true }
        if (it.kind === "taskproject") { listId = it.id; l.back(); return true }
        if (it.kind === "taskdue") { due = it.index; l.back(); return true }
        if (it.kind === "taskopen") { run(["task", String(it.number)]); return true }
        if (it.kind === "tasksapp") { run([]); return true }
        return false
    }
    function shiftActivate(it) { if (it.kind === "taskfield") add(true) }
    // Typed and left for Project or Due: kept, and added from the field's row later
    function commitField(it, text) { launcher.keepSelection(); draft = text.trim(); return true }

    function run(args) { Quickshell.execDetached([app].concat(args)); launcher.open = false }
    function add(andDo) {
        const l = launcher
        const title = (l.query.trim() || draft).trim()
        if (!title || busy) { l.shakeNow(); return }
        l.keepSelection()
        busy = true; error = ""
        const d = dues[due].key
        adder.andDo = andDo
        // "--" before the title: one that starts with "-" is no option
        adder.command = [app, "add", "--json"].concat(listId ? ["--list", listId] : [])
            .concat(d ? ["--due", d] : []).concat(["--", title])
        adder.running = true
    }

    Sh {
        id: lists
        command: ["bash", "-c", 'cat "$1/quick-add-list" 2>/dev/null; echo; "$2" lists --json', "sh", t.stateDir, t.app]
        onResult: text => {
            const cut = text.indexOf("\n")
            const last = text.slice(0, cut).trim()
            let all = []
            try { all = JSON.parse(text.slice(cut + 1)) } catch (e) { t.error = "Couldn't read the projects (tasks lists)."; return }
            t.launcher.keepSelection()
            const open = all.filter(l => !l.archived)
            const pinned = open.filter(l => l.pinned > 0).sort((a, b) => a.pinned - b.pinned)
            t.projects = pinned.concat(open.filter(l => !(l.pinned > 0)))
            if (!t.project) t.listId = (t.projects.find(p => p.id === last) || t.projects[0] || { id: "" }).id
        }
    }
    Sh {
        id: todayProc
        command: [t.app, "list", "--view", "today", "--json"]
        onResult: text => {
            try { t.today = (JSON.parse(text).tasks || []).filter(x => !x.done).slice(0, t.shown) } catch (e) { return }
            t.launcher.keepSelection()
        }
    }
    Sh { id: keep }
    Sh {
        id: adder
        property bool andDo: false
        onResult: text => {
            const l = t.launcher
            t.busy = false
            l.keepSelection()
            let x = null
            try { x = JSON.parse(text) } catch (e) { }
            if (!x || !x.number) { t.error = text.trim() || "Couldn't add the task."; return }
            l.clearQuery(); t.draft = ""; t.added = x
            keep.command = ["bash", "-c", 'mkdir -p "$1" && printf "%s\\n" "$2" > "$1/quick-add-list"', "sh",
                            t.stateDir, x.list_id || t.listId]
            keep.running = true
            if (andDo) t.run(["do", String(x.number)])
            else todayProc.running = true
        }
    }
}
