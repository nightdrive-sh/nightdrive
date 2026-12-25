import QtQuick
import Quickshell

// The launcher's Tools › Schedule (Dashboard #3152, part 5 of #3121): a command, or a message to Claude, run once later.
// Pick when (minutes, a time of day, wake or login, arriving at or leaving a place of Settings › Locations: PlacesLevels.qml,
// #3281; or type it: 25, 1h30m, 14:45, arrive work), then type what and Enter. How the
// line is read shows on its row before Enter (Run or Ask Claude), and the row under it is the other reading. The
// waiting ones are listed under the choices: Enter twice (or ⌘⌫ twice) cancels one, Ctrl+Enter runs it now (a missed
// one, say). hypr/scripts/schedule does the work and the reading: this asks it (`add --dry-run --json`, `list --json`)
// rather than keeping a second copy of its rules here. Launcher.qml asks it like its other level files (levels,
// titles, parents, items, activate, footer, entered, deleteSelected, ctrlActivate).
Item {
    id: r
    property var launcher: null

    readonly property string cmdPath: Quickshell.env("HOME") + "/.config/hypr/scripts/schedule"
    readonly property var presets: [15, 30, 60]
    property var pending: []        // schedule list --json's commands: by time, then wake and login
    // When, as picked on the way to Schedule › What: { when: "15" | "14:45" | "wake" | "login" | "arrive work", label }
    property var pick: ({ when: "15", label: "In 15 min" })
    // The script's reading of what is typed: { level, query, row } with row its --dry-run --json answer ({error} or a
    // row: when, clock, minutes_left, kind, command). A row is shown only for the query it was asked about.
    property var reading: ({ level: "", query: "", row: null })

    readonly property var levels: ["schedule", "schedulewhat"]
    readonly property var inputs: ["schedulewhat"]  // a text field: ⌘⇧V pastes into it (ClipPicker)
    readonly property var titles: ({ schedule: "Tools › Schedule", schedulewhat: "Schedule › " + pick.label })
    readonly property var parents: ({ schedule: "tools", schedulewhat: "schedule" })
    // Tools' row (LauncherMenus.qml), with how many wait
    readonly property var toolRow: ({ kind: "nav", name: "Schedule", glyph: "calendar-clock", target: "schedule",
                                      summary: pending.length ? pending.length + " waiting" : undefined,
                                      extra: "later run command timer at wake login ask claude message ajasta" })

    function clock(ms) { return Qt.formatTime(new Date(ms), "HH:mm") }
    function span(m) {
        if (m < 60) return m + " min"
        const h = Math.floor(m / 60), rest = m % 60
        return h + " h" + (rest ? " " + rest + " min" : "")
    }
    readonly property var places: launcher ? launcher.levels.places : null
    // On wake, At login, On arriving: work (the script's arrive and leave, #3278), At 14:45
    function whenLabel(row) { return row.clock ? "At " + row.clock : places.eventLabel(row.when, row.place) }
    function whenGlyph(when) {
        return when === "wake" ? "sunrise" : when === "login" ? "log-in" : when === "arrive" ? "map-pin-check" : when === "leave" ? "map-pin-x" : "calendar-clock"
    }
    function whenRow(when, name, glyph, summary) { return { kind: "schedulewhen", when: when, name: name, glyph: glyph, summary: summary } }
    // What a kind is called on its row: the same words as the script's list (Run, Ask Claude)
    function kindName(k) { return k === "claude" ? "Ask Claude" : "Run" }
    function kindGlyph(k) { return k === "claude" || k === "followup" ? "bot" : "terminal" }
    function fresh(level, q) { return reading.level === level && reading.query === q ? reading.row : null }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "scheduled") return "Enter twice or Cmd+Backspace twice: cancel  ·  Ctrl+Enter: run now"
        if (level === "schedulewhat") return cur.kind === "scheduleadd" ? "Enter: " + kindName(cur.as) + " " + pick.label.toLowerCase()
                                             + "  ·  ↑↓: Run or Ask Claude  ·  Esc: other time" : "Esc: other time"
        if (level === "schedule") return "Enter: then what to run  ·  or type the minutes, a time or an event: 25, 14:45, arrive work"
        return ""
    }
    function opened() { listProc.running = true }
    function entered(level) {
        if (level === "schedule") { listProc.running = true; places.refresh() }
        check()
    }
    function shiftActivate(it) {}

    function items(level, q) {
        if (level === "schedulewhat") return whatRows(launcher.query.trim())   // as typed: q is lower-cased
        if (level !== "schedule") return []
        const now = Date.now()
        let rows
        if (q !== "") {   // typed: the script says what time that is, or why not
            const row = fresh(level, launcher.query.trim())
            rows = !row ? launcher.hint("…")
                 : row.error ? launcher.hint("Minutes up to a week (25, 90m, 1h30m), a time of day (14:45), wake, login or arrive LOCATION")
                 : [{ kind: "schedulewhen", when: launcher.query.trim(), name: whenLabel(row),
                      glyph: whenGlyph(row.clock ? "" : row.when),
                      summary: row.clock ? "in " + span(Math.max(1, row.minutes_left)) : undefined }]
        } else {
            rows = [{ kind: "header", name: "Run" }].concat(presets.map(m => ({
                kind: "schedulewhen", when: String(m), name: "In " + span(m), glyph: "timer", summary: "at " + clock(now + m * 60000) })),
                [whenRow("wake", "On wake", "sunrise", "the first unlock after sleep"),
                 whenRow("login", "At login", "log-in", "the next login")],
                places.eventRows((when, name, glyph) => whenRow(when, name, glyph)))
        }
        // Two notes, not one: a note row is a single line and would be cut off at the launcher's width
        if (!pending.length) return q !== "" ? rows : rows.concat([
            { kind: "note", name: "A command runs as typed; other text goes to Claude as a message." },
            { kind: "note", name: "A notification then says what ran and how it went." }])
        return rows.concat([{ kind: "header", name: "Waiting" }], pending.map(waitingRow))
    }
    function whatRows(line) {
        if (line === "") return [{ kind: "hint", name: "Type a command, or a message to Claude" }]
        const row = fresh("schedulewhat", line)
        if (row && row.error) return launcher.hint(row.error)
        const read = row ? row.kind : ""   // "" until the script has read it: Enter then lets it decide
        const first = { kind: "scheduleadd", as: read, name: line, glyph: kindGlyph(read),
                        summary: read ? kindName(read) : "…" }
        if (!read) return [first]
        const other = read === "claude" ? "run" : "claude"
        return [first, { kind: "scheduleadd", as: other, name: line, glyph: kindGlyph(other), dimmed: true,
                         summary: kindName(other) + " instead" }]
    }
    function waitingRow(p) {
        const when = p.when === "wake" ? "on wake" : p.when === "login" ? "at login"
                   : !p.clock ? (p.state === "missed" ? "missed · Ctrl+Enter: run · " : p.state === "unlock" ? "waits for the unlock · " : "")
                                + places.eventPhrase(p.when, p.place)   // on arriving at work
                   : p.state === "missed" ? "missed " + p.clock + " · Ctrl+Enter: run"
                   : p.state === "unlock" ? "waits for the unlock"
                   : p.state === "due" ? "running"
                   : "at " + p.clock + " · in " + span(Math.max(1, p.minutes_left))
        return { kind: "scheduled", id: p.id, name: p.command, glyph: kindGlyph(p.kind), armKey: "schedule:" + p.id,
                 // Claude's follow-up (#5540, `followup`): how often it comes back, from its row
                 summary: (p.kind === "claude" ? "Ask Claude" + (p.to ? " → " + p.to : "") + " · "
                           : p.kind === "followup" ? "Follow-up, " + p.how_often + " · " : "") + when
                          + (p.by === "claude" ? " · by Claude" : "") }   // added by a session (schedule_add, #3151)
    }

    function activate(it) {
        const l = launcher
        if (it.kind === "schedulewhen") {
            pick = { when: it.when, label: it.name }
            l.go("schedulewhat")
            return true
        }
        if (it.kind === "scheduleadd") {
            l.open = false
            // Its error message is in the text (stderr merged). A reading picked on its row is said with --run or
            // --claude; before the script has read it, it decides itself.
            addProc.run([cmdPath, "add", "--json"].concat(it.as ? ["--" + it.as] : [], [pick.when, "--", it.name]))
            return true
        }
        if (it.kind === "scheduled") { cancel(it); return true }
        return false
    }
    // Ctrl+Enter on a waiting one: it runs now, whatever it waits for (its notification says how it went)
    function ctrlActivate(it) {
        if (!it || it.kind !== "scheduled") return false
        launcher.open = false
        changeProc.run([cmdPath, "run", it.id])
        return true
    }
    // ⌘⌫ (IPC deleteSelected) or Delete on a waiting one with nothing typed: the same as Enter on it
    function deleteSelected() {
        const l = launcher
        if (l.level !== "schedule" || l.query !== "") return false
        const it = l.results[l.selIndex]
        if (!it || it.kind !== "scheduled") { l.shakeNow(); return true }
        cancel(it)
        return true
    }
    function cancel(it) {
        if (!arm(it.armKey)) return
        pending = pending.filter(p => p.id !== it.id)   // gone at once; the list is read again after
        launcher.keepSelection()
        changeProc.run([cmdPath, "cancel", it.id])
    }
    function arm(key) {
        if (launcher.armed !== key) { launcher.armed = key; disarmTimer.restart(); return false }
        launcher.armed = ""
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (r.launcher) r.launcher.armed = "" }

    // The reading follows the typing, a moment after it stops: one python start per pause, not per key
    function check() { checkTimer.restart() }
    Timer { id: checkTimer; interval: 150; onTriggered: r.ask() }
    Connections {
        target: r.launcher
        function onQueryChanged() { if (r.levels.indexOf(r.launcher.level) >= 0) r.check() }
    }
    function ask() {
        const l = launcher
        if (!l || levels.indexOf(l.level) < 0) return
        const q = l.query.trim()
        if (q === "" || fresh(l.level, q)) return
        if (checkProc.running) { checkTimer.restart(); return }   // one at a time: asked again once it is done
        checkProc.asked = { level: l.level, query: q }
        checkProc.command = [cmdPath, "add", "--dry-run", "--json"].concat(l.level === "schedule" ? [q, "--"] : [pick.when, "--", q])
        checkProc.running = true
    }
    Sh {
        id: checkProc
        property var asked: ({})
        onResult: text => {
            let row
            try { row = JSON.parse(text) } catch (e) { row = { error: text.trim() || "schedule failed" } }
            r.reading = { level: asked.level, query: asked.query, row: row }
        }
    }
    Sh {
        id: listProc
        command: [r.cmdPath, "list", "--json"]
        onResult: text => { try { r.pending = JSON.parse(text).commands || [] } catch (e) { r.pending = [] } }
    }
    // Not added (no systemd user session, a line that doesn't parse): said in a notification, as the launcher is closed
    ShQueue {
        id: addProc
        onDone: (job, text) => {
            try { JSON.parse(text); listProc.running = true }
            catch (e) { Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "Schedule", "Not scheduled", text.trim() || "schedule failed"]) }
        }
    }
    // Cancel and run now, one at a time and in order (a quick second cancel isn't lost, #4755), read back after the last
    ShQueue { id: changeProc; onDone: if (!busy) listProc.reread() }
}
