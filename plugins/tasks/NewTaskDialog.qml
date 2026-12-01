import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs
import qs.kit

// Tasks' New task over the whole desktop (#4088): a window of its own in the shell (plugin-parts lists it as one of the
// plugin's dialogs while Tasks is on), only for adding a task. Hyper Space (bindings.lua), the launcher's Add task
// (TasksLevels.qml) and the top bar menu's Add task open it on the focused screen. The card is the Tasks window's own
// New task (the kit's AppPrompt): what is typed is the task, ⏎ adds it, ⇧⏎ adds it and starts Do task, ⌃⇧⏎ adds it
// and opens it in the Tasks window (`tasks task N`, #4100), Esc or a click outside closes it. Under the field the project it goes in and its due, as chips (Tab, then ← →); the project last
// added to is kept for the next time (STATE_FILE), the due starts at Today each time, as in the window. Everything is
// `tasks …` as it is: nothing is worked out here. A failed add opens the card again with the text and the error.
//   qs ipc call newTask open | toggle | close
PanelWindow {
    id: win

    readonly property var dues: [{ id: "today", name: "Today" }, { id: "tomorrow", name: "Tomorrow" },
                                 { id: "none", name: "No due" }]
    // The plugin's command by its path: ~/.local/bin may not be in Quickshell's PATH. bin/tasks, not lib/cli.py: an
    // open window shows the change at once (its `change`)
    readonly property string app: Qt.resolvedUrl("bin/tasks").toString().replace(/^file:\/\//, "")
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                       + "/nightdrive/tasks"

    property bool open: false
    property var projects: []      // tasks lists --json: the pinned first, in their order, then the rest; no archived
    // The chips' picks, so a pick made with the keys or a click and one set here (the project kept) are the same value
    property alias listId: projectChips.picked
    property alias due: dueChips.picked

    function show(text, error) {
        const f = Hyprland.focusedMonitor
        screen = (f && Quickshell.screens.find(s => s.name === f.name)) || Quickshell.screens[0]
        if (!error) due = "today"
        open = true
        prompt.ask("New task", text || "", t => win.add(t, ""), -1, error || "", t => win.add(t, "do"),
                   t => win.add(t, "task"))
        lists.running = true
    }
    function hide() { if (prompt.visible) prompt.answer(false); open = false }

    IpcHandler {
        target: "newTask"
        function open(): void { win.show("", "") }
        function toggle(): void { if (win.open) win.hide(); else win.show("", "") }
        function close(): void { win.hide() }
    }

    // then: "" to only add it, else the `tasks` subcommand that takes it next by its number: do, or task (open it)
    function add(title, then) {
        if (!title) return
        adder.title = title
        adder.then = then
        // "--" before the title: one that starts with "-" is no option
        adder.command = [app, "add", "--json"].concat(listId ? ["--list", listId] : [])
            .concat(due !== "none" ? ["--due", due] : []).concat(["--", title])
        adder.running = true
    }

    visible: open
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    WlrLayershell.namespace: "new-task"

    AppLook { id: look }

    AppPrompt {
        id: prompt
        c: look
        altLabel: "Add and do"
        thirdLabel: "Add and open"
        onClosed: win.open = false
        // Tab and ⇧Tab go round the field, Project and Due; the field passes on the keys it doesn't use, and so do the chips
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Tab && e.key !== Qt.Key_Backtab) return
            const order = [prompt.input, projectChips, dueChips].filter(x => x.visible)
            const i = order.findIndex(x => x.activeFocus)
            const n = e.key === Qt.Key_Backtab ? -1 : 1
            order[((i + n) % order.length + order.length) % order.length].forceActiveFocus()
            e.accepted = true
        }

        AppChips {
            id: projectChips
            width: parent.width
            visible: win.projects.length > 0
            c: look
            label: "Project"
            options: win.projects.map(p => ({ id: p.id, name: p.name, color: p.color }))
            picked: ""
            onAccepted: prompt.answer(true, false)
            onEscaped: prompt.answer(false)
        }
        AppChips {
            id: dueChips
            width: parent.width
            c: look
            label: "Due"
            options: win.dues
            picked: "today"
            onAccepted: prompt.answer(true, false)
            onEscaped: prompt.answer(false)
        }
        // The answers' footer (AppPrompt's Add, Add and do and Add and open) is its own last child: these go above it
    }

    Sh {
        id: lists
        command: ["bash", "-c", 'cat "$1/quick-add-list" 2>/dev/null; echo; "$2" lists --json', "sh", win.stateDir, win.app]
        onResult: text => {
            const cut = text.indexOf("\n")
            const last = text.slice(0, cut).trim()
            let all = []
            try { all = JSON.parse(text.slice(cut + 1)) } catch (e) { return }
            const open = all.filter(l => !l.archived)
            const pinned = open.filter(l => l.pinned > 0).sort((a, b) => a.pinned - b.pinned)
            win.projects = pinned.concat(open.filter(l => !(l.pinned > 0)))
            if (!win.projects.find(p => p.id === win.listId))
                win.listId = (win.projects.find(p => p.id === last) || win.projects[0] || { id: "" }).id
        }
    }
    Sh { id: keep }
    Sh {
        id: adder
        property string title: ""
        property string then: ""
        onResult: text => {
            let x = null
            try { x = JSON.parse(text) } catch (e) { }
            if (!x || !x.number) { win.show(adder.title, text.trim() || "Couldn't add the task."); return }
            keep.command = ["bash", "-c", 'mkdir -p "$1" && printf "%s\\n" "$2" > "$1/quick-add-list"', "sh",
                            win.stateDir, x.list_id || win.listId]
            keep.running = true
            if (adder.then) Quickshell.execDetached([win.app, adder.then, String(x.number)])
        }
    }
}
