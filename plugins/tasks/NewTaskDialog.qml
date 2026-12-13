import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs
import qs.kit
import "app/Status.js" as Status

// Tasks' New task from anywhere (#4088): a window of its own in the shell (plugin-parts lists it as one of the plugin's
// dialogs while Tasks is on), only for adding a task. Hyper Space (bindings.lua), the launcher's Add task
// (TasksLevels.qml) and the top bar menu's Add task open it on the focused screen. A floating window (#4104), no longer
// an overlay that dimmed the desktop and held the keyboard: what is behind stays in sight and usable, and a drag on the
// card (or ⌘ and a drag) moves it aside. Its rule is in hyprland.lua. The card is the Tasks window's own New task (the
// kit's AppPrompt, bare: the card is the window): what is typed is the task, ⏎ adds it, ⇧⏎ adds it and starts Do task,
// ⌃⇧⏎ adds it and opens it in the Tasks window (`tasks task N`, #4100), Esc closes it. Under the field the project it
// goes in and its due, as the kit's chips and segments (Tab, then ← →); the project last
// added to is kept for the next time (STATE_FILE), the due starts at Today each time, as in the window. The due's Pick a
// day (#4959) shows the kit's date field under it with its month open: a day typed or picked (⏎, a click) takes the
// keys back to the title, so ⏎, ⇧⏎ and ⌃⇧⏎ add it from there; the window grows while the month is open. Everything is
// `tasks …` as it is: nothing is worked out here. A failed add opens the card again with the text and cli.py's error.
// What is typed is on disk until it is added or Esc closes the card (#5048, the kit's AppDraft): after a crash of the
// shell, a kill or a power cut the next New task opens with it, and after the shell's reload the card opens again.
// A picture or files pasted (⌘V) show under the field, as in the window's New task (#5094, the kit's ClaudePaste): kept
// in Tasks' own folder until the task is added, then attached to it, before Do task starts; Esc takes them away again.
//   qs ipc call newTask open | toggle | close
FloatingWindow {
    id: win

    readonly property var dues: [{ id: "today", name: "Today" }, { id: "tomorrow", name: "Tomorrow" },
                                 { id: "none", name: "No due" },
                                 { id: "pick", name: dayPicker.day ? Regional.format(dayPicker.day, "short") : "Pick a day…" }]
    // The plugin's command by its path: ~/.local/bin may not be in Quickshell's PATH. bin/tasks, not lib/cli.py: an
    // open window shows the change at once (its `change`)
    readonly property string app: Qt.resolvedUrl("bin/tasks").toString().replace(/^file:\/\//, "")
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                       + "/nightdrive/tasks"

    property bool open: false
    property var projects: []      // tasks lists --json: in the sidebar's order (Status.ordered); no archived
    // The chips' picks, so a pick made with the keys or a click and one set here (the project kept) are the same value
    property alias listId: projectChips.picked
    property alias due: dueChips.picked

    // What `--due` gets: the picked day's date, or today when none is picked (yet)
    function dueValue() { return due !== "pick" ? due : dayPicker.day || "today" }
    // A failed add's due back on its chips: one of them, or a picked day
    function setDue(when) {
        if (dues.some(d => d.id === when && d.id !== "pick")) { due = when; return }
        dayPicker.set(when)
        due = "pick"
    }
    function show(text, error, files) {
        if (!error) { due = "today"; dayPicker.set("") }
        pastes.files = files || []
        open = true
        prompt.ask("New task", text || "", t => win.add(t, ""), -1, error || "", t => win.add(t, "do"),
                   t => win.add(t, "task"))
        lists.running = true
    }
    // Opened anew: a failed add waiting comes first, so it isn't left until the card closes again
    function fresh() {
        failed = failed.concat(shelved)
        shelved = []
        if (failed.length) nextFailure(); else show("", "")
    }
    // Something in the card that would be lost with it
    readonly property bool written: open && (prompt.input.text.trim() !== "" || pastes.files.length > 0)
    // The pictures go on with their task: the row empties without removing them
    function takeFiles() {
        const f = pastes.files
        pastes.files = []
        return f
    }
    // Not Esc's doing (that is the prompt's own): what is typed waits for the next time (#5048)
    function hide() {
        if (written && prompt.done)
            shelved = shelved.concat([{ title: prompt.input.text, due: dueValue(), list: listId, files: takeFiles(), shelved: true }])
        if (prompt.done) prompt.answer(false)
        open = false
    }
    // Already open behind another window: brought forward with what is typed in it, rather than started again. By its
    // address, as Hyprland ignores Qt's requestActivate here and a title alone could match another app's window
    function raise() {
        const t = Hyprland.toplevels.values.find(t => t.title === win.title && t.wayland && t.wayland.appId === "org.quickshell")
        if (t) Quickshell.execDetached(["hyprctl", "dispatch", `hl.dsp.focus({ window = "address:0x${t.address}" })`])
        prompt.input.forceActiveFocus()
    }
    readonly property bool inFront: prompt.input.Window.active
    readonly property bool dayPickerOpen: dayPicker.isOpen

    IpcHandler {
        target: "newTask"
        function open(): void { if (win.open) win.raise(); else win.fresh() }
        function toggle(): void { if (!win.open) win.fresh(); else if (win.inFront) win.hide(); else win.raise() }
        function close(): void { win.hide() }
    }

    // then: "" to only add it, else the `tasks` subcommand that takes it next by its number: do, or task (open it).
    // Each add keeps its own title and then in its call (#4768): a second quick add no longer takes the first one's.
    // Before the projects are read (a quick ⏎ on the first open) it waits for them, so it goes in the project kept
    // rather than the default list, which would then be kept too
    property var waiting: []
    property bool loaded: false
    // Adds on their way, and everything not known to be a task yet: the card's text, those waiting and failed
    property var sending: []
    property var shelved: []                // typed as the card was closed, by ⌘W say: there as it is opened next
    readonly property var unsaved: {
        const all = failed.concat(shelved, waiting.map(w => ({ title: w.title, due: w.due, list: listId, files: w.files })), sending)
        if (written) all.unshift({ title: prompt.input.text, due: dueValue(), list: listId, files: pastes.files })
        return all.length ? all : null
    }
    AppDraft {
        name: "new-task"
        inWindow: true
        ipc: false                          // the shell: no app's quit ends it
        value: win.unsaved
        put: (all, reloaded) => {
            // As failed adds are: each in the card in its turn. An add under way as the shell ended may have gone
            win.shelved = win.shelved.concat(all.filter(a => a.shelved))        // closed by the user: not by itself
            win.failed = win.failed.concat(all.filter(a => !a.shelved).map(a => ({ title: a.title, due: a.due, list: a.list, files: a.files,
                error: a.error || (a.under ? "Nightdrive closed as this was being added: look whether it is in Tasks already."
                                           : reloaded ? "" : "Not added yet: it was being written when Nightdrive closed.") })))
            if (reloaded) win.nextFailure()
            return true
        }
        onFailed: why => console.warn("New task: " + why)
    }
    function add(title, then) {
        if (!title) return
        if (!loaded) { waiting = waiting.concat([{ title: title, then: then, due: dueValue(), files: takeFiles() }]); return }
        send(title, then, listId, dueValue(), takeFiles())
    }
    function send(title, then, list, when, files) {
        const under = { title: title, due: when, list: list, files: files, under: true }
        sending = sending.concat([under])
        // "--" before the title: one that starts with "-" is no option
        adder.run(["add", "--json"].concat(list ? ["--list", list] : []).concat(when !== "none" ? ["--due", when] : [])
                  .concat(["--", title]), (x, err) => {
            win.sending = win.sending.filter(s => s !== under)
            // err: cli.py's own words, its last line on stderr (AppCli)
            if (!x || !x.number) {
                win.failed = win.failed.concat([{ title: title, due: when, list: list, files: files, error: err || "Couldn't add the task." }])
                win.nextFailure()
                return
            }
            keep.command = ["bash", "-c", 'mkdir -p "$1" && printf "%s\\n" "$2" > "$1/quick-add-list"', "sh",
                            win.stateDir, x.list_id || list]
            keep.running = true
            const go = () => { if (then) Quickshell.execDetached([win.app, then, String(x.number)]) }
            if (files.length) win.attach(x, files.map(f => f.path), go); else go()
        })
    }
    // The pictures to the task added, then out of Tasks' own folder; go after that, so Do task's session finds them
    // among the attachments. The card is closed by then, so a failure is a notification
    function attach(task, paths, go) {
        adder.run(["attach", "--json", "--", String(task.number)].concat(paths), (d, err) => {
            if (d) adder.run(["unpaste", "--json", "--"].concat(paths))
            else Quickshell.execDetached(["notify-send", "-a", "Tasks", "#" + task.number + " was added without what you pasted", err])
            go()
        })
    }
    // Failed adds, each shown with its own title, error and due in turn: only in a card closed or still empty, so a
    // second failure or one coming in while something new is typed never replaces what the field has (#4768)
    property var failed: []
    function nextFailure() {
        if (!failed.length || written) return
        const f = failed[0]
        failed = failed.slice(1)
        show(f.title, f.error, f.files)
        setDue(f.due)
        if (f.list) listId = f.list
    }
    function flush() {
        loaded = true
        const w = waiting
        waiting = []
        for (const a of w) send(a.title, a.then, listId, a.due, a.files)
    }

    visible: open
    // Closed by Hyprland (⌘Q, ⌘W)
    onVisibleChanged: if (!visible) hide()
    title: "New task"
    color: look.solid
    // The card's own size, fixed: Hyprland floats a window that can't be resized, and it grows as the chips or a
    // failed add's error come in
    implicitWidth: 560
    // and, while Pick a day's month is open, room for it under the date field (AppDatePicker places it there)
    implicitHeight: Math.max(1, Math.ceil(prompt.fullHeight), dayPicker.isOpen ? Math.ceil(dayPicker.below) : 0)
    minimumSize: Qt.size(implicitWidth, implicitHeight)
    maximumSize: Qt.size(implicitWidth, implicitHeight)

    AppLook { id: look }

    AppPrompt {
        id: prompt
        c: look
        bare: true
        cardWidth: win.width
        cardTop: 0
        okLabel: "Add"
        altLabel: "Add and do"
        thirdLabel: "Add and open"
        // Added or closed as a window they are taken by now: left are Esc's
        onClosed: { win.open = false; pastes.discard(); Qt.callLater(win.nextFailure) }
        paste: (field, e) => {
            if (!pastes.isPaste(e)) return false
            pastes.paste(field)
            return true
        }
        hold: paster.busy
        // Tab and ⇧Tab go round the field, Project and Due; the field passes on the keys it doesn't use, and so do the chips
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Tab && e.key !== Qt.Key_Backtab) return
            const order = [prompt.input, projectChips, dueChips, dayPicker.input].filter(x => x.visible)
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
            // Each project's icon in its colour, as the sidebar has it (Status.projectRows): a folder when it has none
            options: win.projects.map(p => ({ id: p.id, name: p.name, color: p.color, icon: p.icon || "folder" }))
            // Hundreds of projects keep the window on the screen (#4768): five rows, the rest scrolled to, the pick in sight
            maxHeight: 5 * chipHeight + 4 * 6
            // Tab is the card's, round its three: Qt's own chain took it here first and never went back to the field
            activeFocusOnTab: false
            picked: ""
            onAccepted: prompt.answer(true, false)
            onEscaped: prompt.answer(false)
        }
        AppChips {
            id: dueChips
            width: parent.width
            c: look
            label: "Due"
            segmented: true
            activeFocusOnTab: false
            options: win.dues
            picked: "today"
            onAccepted: prompt.answer(true, false)
            onEscaped: prompt.answer(false)
            // Picked with the keys or a click: on to the day, its month open
            onPickedChanged: if (picked === "pick" && win.open) Qt.callLater(dayPicker.start)
        }
        AppDatePicker {
            id: dayPicker
            visible: win.due === "pick"
            width: 200
            c: look
            label: "Day"
            // Where the month's bottom comes in the window when it opens under the field: the window's height then
            // (the prompt fills the window; y and fullHeight read so it follows the column's layout)
            readonly property real below: isOpen ? (y, prompt.fullHeight, frame.mapToItem(prompt, 0, 0).y + frame.height + 4 + 6 * 32 + 70 + 8) : 0
            function start() {
                input.forceActiveFocus()
                open()
            }
            // Tab is the card's, as the chips' (Qt's chain would keep it from the card's round)
            Component.onCompleted: input.activeFocusOnTab = false
            onPicked: Qt.callLater(() => prompt.input.forceActiveFocus())
            onAccepted: prompt.input.forceActiveFocus()
            onEscaped: prompt.answer(false)
        }
        ClaudePaste {
            id: pastes
            width: parent.width
            cli: paster
            c: look
            toast: QtObject { function show(text) { prompt.hint = text } }      // no toasts here: the hint line
            onPasted: if (!win.open) discard()      // Esc came before it
        }
        // The answers' footer (AppPrompt's Add, Add and do and Add and open) is its own last child: these go above it
    }

    Sh {
        id: lists
        command: ["bash", "-c", 'cat "$1/quick-add-list" 2>/dev/null; echo; "$2" lists --json', "sh", win.stateDir, win.app]
        onResult: text => {
            const cut = text.indexOf("\n")
            const last = text.slice(0, cut).trim()
            let all = null
            try { all = JSON.parse(text.slice(cut + 1)) } catch (e) { }
            if (all) {
                win.projects = Status.ordered(all.filter(l => !l.archived))
                if (!win.projects.find(p => p.id === win.listId))
                    win.listId = (win.projects.find(p => p.id === last) || win.projects[0] || { id: "" }).id
            }
            // Unreadable, an add waiting goes all the same: in the list a task goes in when none is named
            win.flush()
        }
    }
    Sh { id: keep }
    // Its own, so a paste doesn't wait for an add under way
    AppCli { id: paster; command: [win.app]; failure: "Couldn't paste it." }
    AppCli { id: adder; command: [win.app]; failure: "Couldn't add the task." }
}
