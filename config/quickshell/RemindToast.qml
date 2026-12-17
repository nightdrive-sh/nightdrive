import QtQuick
import Quickshell
import Quickshell.Io

// Quick reminders (Dashboard #3118) as a banner of their own below the top bar, not a notification: among the many
// notifications one the user set for themselves went unseen. It comes with the urgent sound and shows through Do Not
// Disturb (the user asked for it). Several due at once are rows of one card, newest at the bottom (RemindRow.qml).
// A reminder that came stays open until Done (#4268, hypr/scripts/remind_open.py), so each row says what became of it:
//   Done                      remind done ID          gone for good (Claude's remind_done can reopen it)
//   Later › 15 min, 1 h, Tomorrow 9:00    remind later ID 15|60|tomorrow   waits again as itself
//   Later › Make a task       tasks add --due today, then remind done ID   (Tasks on only, #4273)
//   a two-finger swipe        remind closed ID        not done: still open, marked closed (SwipeOff.qml; the whole
//                                                     card when it has one row, else the row swiped)
// hypr/scripts/remind_open.tell shows it:  qs ipc call remind ring ID MESSAGE NOTE  (without Quickshell, or with an
// older one that has no such target, the script sends a notification instead). At Quickshell's start (a restart, a
// crash) it reads `remind open --json` and shows again the open ones whose banner wasn't closed, without the sound.
Toast {
    id: card
    property var rows: []                 // [{ id, message, note }], oldest first
    readonly property int rowHeight: 58
    readonly property string cmd: Quickshell.env("HOME") + "/.config/hypr/scripts/remind"
    cardWidth: RemindOpen.tasksOn ? 600 : 500   // Later's menu of three (and Make a task) beside the message
    cardHeight: rows.length * rowHeight + 8
    clickable: true                       // the clicks are the rows' buttons; the rest of the card does nothing
    shown: rows.length > 0
    // Its own look among the toasts: the theme's colour round it, so it reads as an alarm and not as a volume change
    border { width: 1; color: Theme.primary }
    radius: 14      // the kit's card, as ClaudeConfirm's (#4917)
    function drop(id) { rows = rows.filter(r => r.id !== id) }
    // The row goes at once; the script keeps the record. A Later whose timer doesn't start leaves it open, so its row
    // comes back (a Done or closed that fails had nothing open to act on: gone is right)
    function act(id, args) {
        const row = rows.find(r => r.id === id)
        drop(id)
        runner.createObject(card, { command: [cmd].concat(args), back: args[0] === "later" ? row || null : null })
    }
    Component {
        id: runner
        Process {
            property var back: null
            running: true
            onExited: code => {
                if (code !== 0 && back) card.add(back.id, back.message, back.note)
                destroy()
            }
        }
    }
    function add(id, message, note) {
        rows = rows.filter(r => r.id !== id).concat([{ id: id, message: message, note: note }])
    }

    // One row: the card itself goes with the fingers
    transform: Translate { x: cardSwipe.dx }
    opacity: 1 - cardSwipe.fade
    SwipeOff {
        id: cardSwipe
        enabled: card.rows.length === 1
        onGone: { const id = card.rows.length ? card.rows[0].id : ""; dx = 0; if (id) card.act(id, ["closed", id]) }
    }

    IpcHandler {
        target: "remind"
        // "ok": the script can't tell otherwise, as qs ipc exits 0 also for a target or function it doesn't find. Not
        // named show: `qs ipc call remind show …` is read as qs ipc's own show
        function ring(id: string, message: string, note: string): string {
            card.add(id, message, note)
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "play", "urgent"])
            return "ok"
        }
        // Off the banner only (the record stays as it is): for one done elsewhere
        function dismiss(id: string): void { card.drop(id) }
        function list(): string { return JSON.stringify(card.rows) }
    }

    // The open ones at start; one rung meanwhile keeps its place (add replaces by id)
    Process {
        running: true
        command: [card.cmd, "open", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                let open = []
                try { open = JSON.parse(text).reminders || [] } catch (e) { return }
                for (const r of open)
                    if (!r.closed && !card.rows.some(x => x.id === r.id)) card.add(r.id, r.message, r.note || "")
            }
        }
    }

    Column {
        anchors { fill: parent; topMargin: 4; bottomMargin: 4 }
        Repeater {
            model: card.rows
            RemindRow {
                width: card.width
                height: card.rowHeight
                swipeable: card.rows.length > 1
                onDone: card.act(modelData.id, ["done", modelData.id])
                onLater: choice => card.act(modelData.id, ["later", modelData.id, choice])
                onClosed: card.act(modelData.id, ["closed", modelData.id])
                // RemindOpen runs it (tasks add, then remind done) and takes the banner's row away with its dismiss
                onMakeTask: RemindOpen.makeTask(modelData.id, modelData.message)
            }
        }
    }
}
