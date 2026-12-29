import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A task's due from its page (Jari, #3881): a click on the due under the title opens a compact month (the kit's
// AppMonthGrid) under it, with the time under the month. A click on a day saves that day with the time in the field (a
// due's own time is kept); No due takes the date away. The keys start on the month: ← → a day, ↑ ↓ a week, PgUp PgDn a
// month, ⏎ saves the day they are on, Tab goes to the time (⏎ there saves both, Tab back). Esc or a click outside
// closes it. It floats as AppMenu does, on the kit's AppFloatCard: no scrim, a soft shadow, moved up to the window's
// content item so nothing on the page covers it. Save shows what ⏎ does, beside No due (#4970). The whole panel (w: DuePanel) still has the words (fri, +3d), Later and priority.
// The list's marked tasks (#4098) come as an array: the day goes to them all, and the time when one is typed, else
// each keeps its own; the time field starts empty and no day is shown picked.
Item {
    id: root
    required property QtObject c
    required property var edits         // TaskEdits
    property var task: null
    property var tasks: []              // the marked ones (#4098); task is then the first
    property var then: null             // a new task's due (NewTaskPrompt, #3911): the pick goes to it, nothing saved
    property bool shown: false
    property string cursor: ""          // the month shown: a day of it, "YYYY-MM-DD"
    property string day: ""             // the day picked: the due's, or one clicked
    signal closed()
    readonly property bool gone: shown && !then && !!task && Status.gone(tasks.length ? tasks : [task], edits.app.tasks)
    onGoneChanged: if (gone) close()

    readonly property Item over: Window.window ? Window.window.contentItem : null
    property Item anchorItem: null
    property int offsetX: -10           // the card's left past the anchor's: 0 under a button (NewTaskPrompt, #5010)
    readonly property int edge: 6

    // t: a task, or the marked tasks
    function open(anchor, t, then) {
        if (!t) return
        tasks = Array.isArray(t) && t.length > 1 ? t : []
        if (Array.isArray(t)) { if (!t.length) return; t = t[0] }
        task = t
        root.then = then || null
        const due = tasks.length ? "" : t.due || ""
        day = due.slice(0, 10)
        cursor = day || Regional.iso(new Date())
        time.text = due.length > 10 ? Regional.time(due.slice(11, 16)) : ""
        anchorItem = anchor
        // Placed before it shows, or the first frame has it where it was the last time when something animates (as
        // AppMenu's, #4301); again once laid out, should the card's height have changed with the task
        place()
        shown = true
        Qt.callLater(place)
        keys.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        time.input.focus = false
        keys.focus = false
        shown = false
        closed()
    }
    function save(d) {
        if (!task) return
        const due = { day: d || cursor, time: time.text.trim() }
        if (then) then(due); else if (tasks.length) edits.setDueAll(tasks, due); else edits.save(task, due)
        close()
    }
    function clear() {
        if (then) then(null); else if (tasks.length) edits.setDueAll(tasks, null); else if (task) edits.clearDue(task)
        close()
    }
    function step(n) {
        const d = new Date(cursor + "T12:00")
        d.setDate(d.getDate() + n)
        cursor = Regional.iso(d)
    }
    // n months on, the day kept where the month has it (31 Jan → 28 Feb)
    function month(n) {
        const d = new Date(cursor + "T12:00")
        const last = new Date(d.getFullYear(), d.getMonth() + n + 1, 0).getDate()
        cursor = Regional.iso(new Date(d.getFullYear(), d.getMonth() + n, Math.min(d.getDate(), last)))
    }
    // Under the due at its left, above it where there's no room below; never past the window's edges
    function place() {
        if (!over || !anchorItem) return
        const a = anchorItem.mapToItem(over, 0, 0)
        card.x = Math.max(edge, Math.min(a.x + offsetX, over.width - card.width - edge))
        const below = a.y + anchorItem.height + 6
        card.y = below + card.height <= over.height - edge ? below
               : Math.max(edge, Math.min(a.y - card.height - 6, over.height - card.height - edge))
    }

    Item {
        readonly property bool ownsSwipe: true      // no going back under it (the kit's AppSwipeNav)
        parent: root.shown && root.over ? root.over : root
        visible: root.shown
        anchors.fill: parent
        z: 1000
        // A click outside closes it, and goes no further
        // (on the click, not the press, so the release doesn't reach the row under it either: AppMenu's, #3934)
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: root.close() }
        PressGuard {}       // nor a click on its parts
        // The month's keys (the grid holds none: AppMonthGrid shows the cursor's day framed)
        Item {
            id: keys
            Keys.onPressed: e => {
                const k = e.key
                if (k === Qt.Key_Left) root.step(-1)
                else if (k === Qt.Key_Right) root.step(1)
                else if (k === Qt.Key_Up) root.step(-7)
                else if (k === Qt.Key_Down) root.step(7)
                else if (k === Qt.Key_PageUp) root.month(-1)
                else if (k === Qt.Key_PageDown) root.month(1)
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (!e.isAutoRepeat) root.save("") }     // not the ⏎ still held from Pick a day… (#4599)
                else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) time.input.forceActiveFocus()
                else if (k === Qt.Key_Escape) root.close()
                else return
                e.accepted = true
            }
        }
        AppFloatCard {
            id: card
            c: root.c
            width: grid.implicitWidth
            height: column.height + 10
            MouseArea { anchors.fill: parent }        // a click between its parts stays in it
            Column {
                id: column
                width: parent.width
                AppMonthGrid {
                    id: grid
                    c: root.c
                    color: "transparent"; border.color: "transparent"
                    cell: 30
                    cursor: root.cursor
                    picked: root.day
                    onClicked: d => root.save(d)
                    onMonthMoved: n => root.month(n)
                }
                // The time on a line of its own, its answers under it: ⏎'s Save and No due beside the field were too
                // wide for the month
                Column {
                    x: 10
                    width: parent.width - 20
                    spacing: 10
                    AppField {
                        id: time
                        c: root.c
                        width: parent.width
                        label: "Time"; hint: Regional.h24 ? "930" : "2pm"
                        keyFilter: e => { if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { keys.forceActiveFocus(); e.accepted = true } }
                        onAccepted: root.save("")
                        onEscaped: root.close()
                    }
                    Flow {
                        width: parent.width
                        spacing: 8
                        AppButton {
                            c: root.c; large: true; strong: true
                            glyph: "check"; label: "Save"; cap: "⏎"
                            onClicked: root.save("")
                        }
                        AppButton {
                            large: true
                            visible: root.tasks.length ? root.tasks.some(x => x.due) : !!root.task && !!root.task.due
                            c: root.c; quiet: true; glyph: "x"; label: "No due"
                            onClicked: root.clear()
                        }
                    }
                }
            }
        }
    }
}
