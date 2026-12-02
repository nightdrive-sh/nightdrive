import QtQuick
import qs
import qs.kit

// w, or a click on the due on a task's page (Jari, #3881): the quick moves first, as a due is mostly pushed on by a
// day, a week or a month: Today, Tomorrow, End of week (Friday), This weekend (Saturday), Next week (Monday), Next
// month (its 1st), each with its date at the right; those that would be today or past aren't offered. Pick a day…
// opens the compact month (DuePopup), No due takes the date away. A due's time is kept. The kit's menu: typing narrows
// it, ↑ ↓ ⏎. The whole panel (DuePanel: words, priority) is ⇧W.
// The list's marked tasks (#4098) come as an array: the day goes to them all, each keeping its own time.
Item {
    id: root
    required property QtObject c
    required property var edits         // TaskEdits: save, clearDue, dayLabel
    required property var popup         // DuePopup
    property string today: ""
    property var task: null
    property var tasks: []              // the marked ones, when w came with marks (#4098); task is then the first
    property var then: null             // a new task's due (NewTaskPrompt, #3911): {day, time} or null, nothing saved
    property Item anchorItem: null
    readonly property bool shown: menu.shown
    signal closed()

    function iso(d) { return Regional.iso(d) }
    function plus(n) { const d = new Date(today + "T12:00"); d.setDate(d.getDate() + n); return d }
    // The next given weekday (0 Sun … 6 Sat) after today
    function next(wd) { const d = plus(0); const n = (wd - d.getDay() + 7) % 7 || 7; return plus(n) }

    // t: a task, or the marked tasks
    function open(anchor, t, then) {
        if (!t) return
        tasks = Array.isArray(t) ? t : []
        if (Array.isArray(t)) { if (!t.length) return; t = t[0] }
        task = t
        root.then = then || null
        anchorItem = anchor
        const now = plus(0), wd = now.getDay()
        const first = new Date(now.getFullYear(), now.getMonth() + 1, 1, 12)
        const days = [
            { text: "Today", day: iso(now), glyph: "sun" },
            { text: "Tomorrow", day: iso(plus(1)), glyph: "sunrise" },
            // Only on Monday to Wednesday: on Thursday it is tomorrow, after Friday it has gone
            wd >= 1 && wd <= 3 ? { text: "End of week", day: iso(next(5)), glyph: "calendar-range" } : null,
            wd >= 1 && wd <= 4 ? { text: "This weekend", day: iso(next(6)), glyph: "sofa" } : null,
            { text: "Next week", day: iso(next(1)), glyph: "calendar" },
            { text: "Next month", day: iso(first), glyph: "calendar-days" }
        ].filter(x => x)
         // A day offered once: on Sunday Next week is Tomorrow, at a month's end Next month may be too
         .filter((x, i, all) => all.findIndex(y => y.day === x.day) === i)
        const items = days.map(x => Object.assign(x, { detail: edits.dayLabel(x.day, today) === x.text ? Regional.format(x.day, "day")
                                                                                                 : edits.dayLabel(x.day, today) }))
        items.push({ text: "Pick a day…", act: "pick", glyph: "calendar-search" })
        if (tasks.length ? tasks.some(x => x.due) : t.due) items.push({ text: "No due", act: "clear", glyph: "x" })
        menu.open(anchor, items)
    }
    function pick(item) {
        const t = task
        if (!t) return
        const many = tasks.length > 1
        if (item.act === "pick") { popup.open(anchorItem, many ? tasks : t, then); return }
        if (item.act === "clear") { if (then) then(null); else if (many) edits.setDueAll(tasks, null); else edits.clearDue(t); return }
        if (many) { edits.setDueAll(tasks, { day: item.day, time: "" }); return }
        const due = t.due || ""
        const next = { day: item.day, time: due.length > 10 ? Regional.time(due.slice(11, 16)) : "" }
        if (then) then(next); else edits.save(t, next)
    }

    AppMenu {
        id: menu
        c: root.c
        title: root.tasks.length > 1 ? "Due of " + root.tasks.length + " tasks" : "Due"
        menuWidth: 260
        // After a pick the keys go back only when no calendar took them
        onPicked: item => root.pick(item)
        onClosed: Qt.callLater(() => { if (!root.popup.shown) root.closed() })
    }
}
