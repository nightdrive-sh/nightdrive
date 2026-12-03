pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// The open reminders (#4271, #3618): the ones that came and aren't yet Done, as `remind open --json` gives them
// (hypr/scripts/remind_open.py). Read again whenever their state file changes, whoever wrote it (the banner, a rule,
// Claude, a shell), so the bar's count on the notifications icon (topbar/scripts/status), the Notifications menu's
// Reminders (RemindMenuSection.qml) and Tools › Remind (RemindLevels.qml) all follow it without a poll.
// Done and Later go through the same command; the row leaves the list at once and the file's change confirms it.
Singleton {
    id: o

    readonly property string cmdPath: Quickshell.env("HOME") + "/.config/hypr/scripts/remind"
    readonly property string stateFile: Quickshell.env("HOME") + "/.local/state/nightdrive/reminders-open.json"

    // [{ id, message, note, came, came_unix, closed, back }], oldest first
    property var rows: []
    readonly property int count: rows.length

    // "came 10:23" (Yesterday, a weekday, a day as the region says), and when it comes back after a close
    function cameText(r) { return "came " + Regional.relative(new Date(r.came_unix * 1000)) }
    function backText(r) {
        if (!r.back) return ""
        return r.back === "login" ? "back at login" : "back " + Regional.relative(new Date(r.back))
    }
    function whenText(r) { const b = backText(r); return cameText(r) + (b ? " · " + b : "") }

    // Later's choices, as `remind later ID 15|60|tomorrow` takes them
    readonly property var laterChoices: [{ arg: "15", label: "15 min" }, { arg: "60", label: "1 h" },
                                         { arg: "tomorrow", label: "Tomorrow 9:00" }]

    // Make a task (#4273): only with the Tasks plugin on; it adds a task due today with the reminder's text and, once
    // added, marks the reminder Done. The message goes in the environment, not the script: it is the user's own text
    readonly property bool tasksOn: Plugins.has("tasks")
    function makeTask(id, message) {
        if (!tasksOn || !/^[A-Za-z0-9_-]{1,64}$/.test(id) || !String(message).trim()) return
        act(id, null, 'tasks=$(command -v tasks || echo "$HOME/.local/bin/tasks")\n'
            + '"$tasks" add --due today -- "$REMIND_TASK" >/dev/null && "$HOME/.config/hypr/scripts/remind" done ' + id,
            { REMIND_TASK: String(message) })
    }

    function done(id) { act(id, ["done", id]) }
    function later(id, choice) { act(id, ["later", id, choice]) }
    function act(id, args, script, env) {
        if (!/^[A-Za-z0-9_-]{1,64}$/.test(id)) return
        rows = rows.filter(r => r.id !== id)
        // Its banner goes too, if it is up (RemindToast.qml): the reminder is answered here
        Quickshell.execDetached(["qs", "ipc", "call", "remind", "dismiss", id])
        // Its error comes in a notification: a Later whose timer didn't start stays open. Ids and choices are
        // letters, digits, - and _ (remind_open.ID), so they need no quoting
        const p = actProc.createObject(o, { script: script || '"$HOME/.config/hypr/scripts/remind" ' + args.join(" "),
                                            environment: env || ({}) })
        p.running = true
    }
    Component {
        id: actProc
        Sh {
            onResult: text => {
                if (exitCode !== 0)
                    Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "Remind", "Reminder not changed",
                                             text.trim() || "remind failed"])
                o.read()
                destroy()
            }
        }
    }

    function read() { if (listProc.running) listProc.again = true; else listProc.running = true }
    Sh {
        id: listProc
        property bool again: false           // asked while running: a write may have landed after this read began
        command: [o.cmdPath, "open", "--json"]
        onResult: text => {
            try { o.rows = JSON.parse(text).reminders || [] } catch (e) { o.rows = [] }
            if (again) { again = false; running = true }
        }
    }

    // The bar's count is the status script's (it reads the file): run it now rather than on its minute
    onCountChanged: TopBar.refresh("notifications")

    FileView {
        path: o.stateFile; watchChanges: true; printErrors: false
        onFileChanged: o.read()
    }
    Component.onCompleted: read()
}
