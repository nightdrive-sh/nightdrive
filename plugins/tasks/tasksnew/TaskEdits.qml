import QtQuick
import qs.kit

// The changes to a task that aren't Claude's (#3874): its note, its due and priority (DuePanel), and Later, each
// through lib/cli.py as Claude's tools and the `tasks` command change them, so the rules are in one place. Every one
// answers with an Undo in the toast and leaves its snapshot for ⌘Z (the window's undoId).
QtObject {
    id: edits
    required property var app           // the window: load(), undo(), undoId
    required property var cli
    required property var toast

    // cli.py's answer to a change: its snapshot for ⌘Z, the words in the toast, the tasks read again
    function done(d, err, words) {
        if (!d) { toast.show(err, { danger: true }); return false }
        app.undoId = d.undo || ""
        toast.show(words(d), { action: "Undo", run: app.undo })
        app.load()
        return true
    }

    // The note, whole (Markdown as typed); then(ok) lets the editor close only once it is saved
    function saveNote(t, text, then) {
        cli.run(["edit", "--json", "--note-file", "-", t.id], (d, err) => {
            const ok = done(d, err, () => "Saved the note of #" + (t.number || ""))
            if (then) then(ok)
        }, text)
    }

    // DuePanel's fields that were changed, as the old window's editor sent them (cli.py edit --stdin): day and time as
    // typed, which lib/when.py reads; priority high, normal or low
    function save(t, changes, then) {
        cli.run(["edit", "--json", "--stdin"], (d, err) => {
            const ok = done(d, err, r => "#" + (r.number || "") + (r.due ? ": due " + r.due_label : ": no due"))
            if (then) then(ok, err)
        }, JSON.stringify(Object.assign({ id: t.id }, changes)))
    }

    // ! : high, or back to normal (a low one becomes high: the key says "this matters")
    function togglePriority(t) {
        if (!t) return
        const to = t.priority === "high" ? "normal" : "high"
        cli.run(["edit", "--json", "--priority", to, t.id],
                (d, err) => done(d, err, () => "#" + (t.number || "") + (to === "high" ? " is high priority" : ": normal priority")))
    }

    // Later, as the notification's (cli.py snooze): an hour from now, or tomorrow for a task due on a day; until: a
    // due as `tasks` reads it (tomorrow, mon, +1h)
    function later(t, until) {
        if (!t) return
        if (t.done) { toast.show("#" + (t.number || "") + " is done."); return }
        cli.run(["snooze", "--json"].concat(until ? ["--until", until] : []).concat([t.id]),
                (d, err) => done(d, err, r => "#" + (r.number || "") + " later: " + r.due_label))
    }

    function clearDue(t) {
        cli.run(["edit", "--json", "--no-due", t.id], (d, err) => done(d, err, () => "#" + (t.number || "") + ": no due"))
    }

    // A day's heading in Upcoming, the region's way, as the old window's: Today, Tomorrow, "Fri 4.12." this week
    function dayLabel(day, today) {
        const d = new Date(day + "T12:00"), now = new Date(today + "T12:00")
        const diff = Math.round((d - now) / 86400000)
        return diff === 0 ? "Today" : diff === 1 ? "Tomorrow"
             : Regional.dayName(d.getDay(), true) + " " + Regional.format(day, "day")
    }
}
