import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// w, or a click on the due on a task's page (Jari, #3881): the quick moves first, as a due is mostly pushed on by a
// day, a week or a month: Today, Tomorrow, End of week (Friday), This weekend (Saturday), Next week (Monday), Next
// month (its 1st), each with its date at the right; those that would be today or past aren't offered. Pick a day…
// opens the compact month (DuePopup), No due takes the date away. A due's time is kept. The kit's menu: typing narrows
// it, ↑ ↓ ⏎. The whole panel (DuePanel: words, priority) is ⇧W.
// Repeat… (#4181, one task) shows the rules its due's day gives (every week on its weekday, every month on its day,
// every year on its date: lib/repeat.py) in the same menu, and Don't repeat when it does.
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
    property alias offsetX: menu.offsetX    // the menu's left past the anchor's: 0 under a button (NewTaskPrompt, #5010)
    readonly property bool shown: menu.shown
    property bool repeating: false      // the menu shows Repeat…'s rules
    property bool reopening: false      // from the days to the rules: the menu closes and opens again, the keys stay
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
        repeating = false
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
        // The days to pick at once, then a line and what asks more or takes the due away (the kit's rule, #5139)
        items.push({ text: "Pick a day…", act: "pick", glyph: "calendar-search", line: true })
        // Not for many at once nor for a new task, whose due isn't saved yet
        if (!tasks.length && !then && !t.done)
            items.push({ text: "Repeat…", act: "repeat", glyph: "repeat", detail: t.repeat_label || "" })
        if (tasks.length ? tasks.some(x => x.due) : t.due) items.push({ text: "No due", act: "clear", glyph: "x" })
        menu.open(anchor, items)
    }
    // Repeat…'s rules, from the task's due's day (today's when it has none), its own marked "On"
    function repeatItems(t) {
        const d = new Date((t.due ? t.due.slice(0, 10) : today) + "T12:00")
        const wd = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"][d.getDay()]
        const n = d.getDate(), m = d.getMonth() + 1
        const last = n === new Date(d.getFullYear(), m, 0).getDate() && n >= 28
        const rules = [
            { text: "Every week on " + Regional.dayName(d.getDay(), false), rule: "weekly:" + wd },
            // A month's last day is every month's last (monthly:31), whatever its length
            { text: last ? "Every month on its last day" : "Every month on the " + n + ordinal(n), rule: "monthly:" + (last ? 31 : n) },
            { text: "Every year on " + Regional.format(Regional.iso(d), "day"), rule: "yearly:" + (m < 10 ? "0" : "") + m + "-" + (n < 10 ? "0" : "") + n }
        ].map(x => Object.assign(x, { act: "rule", glyph: "repeat", detail: x.rule === t.repeat ? "On" : "" }))
        if (t.repeat) rules.push({ text: "Don't repeat", act: "rule", rule: "", glyph: "repeat-off", line: true })
        return rules
    }
    function ordinal(n) { return n % 100 >= 10 && n % 100 <= 20 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" })[n % 10] || "th" }

    function pick(item) {
        const t = task
        if (!t) return
        const many = tasks.length > 1
        if (item.act === "repeat") {
            reopening = true
            Qt.callLater(() => { repeating = true; menu.open(menu.anchorItem, repeatItems(t)); reopening = false })
            return
        }
        if (item.act === "rule") { edits.setRepeat(t, item.rule, item.text.toLowerCase()); return }
        if (item.act === "pick") { popup.open(menu.anchorItem, many ? tasks : t, then); return }
        if (item.act === "clear") { if (then) then(null); else if (many) edits.setDueAll(tasks, null); else edits.clearDue(t); return }
        if (many) { edits.setDueAll(tasks, { day: item.day, time: "" }); return }
        const due = t.due || ""
        const next = { day: item.day, time: due.length > 10 ? Regional.time(due.slice(11, 16)) : "" }
        if (then) then(next); else edits.save(t, next)
    }

    AppMenu {
        id: menu
        c: root.c
        gone: !root.then && !!root.task && Status.gone(root.tasks.length ? root.tasks : [root.task], root.edits.app.tasks)
        title: root.repeating ? "Repeat" : root.tasks.length > 1 ? "Due of " + root.tasks.length + " tasks" : "Due"
        menuWidth: 260
        // After a pick the keys go back only when no calendar took them
        onPicked: item => root.pick(item)
        onClosed: Qt.callLater(() => { if (!root.popup.shown && !root.reopening && !menu.shown) root.closed() })
    }
}
