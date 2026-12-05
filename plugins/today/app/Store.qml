import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// What Today shows: the day's review from `today show --json` (lib/gather.py), read on opening, on ⌘R, every few
// minutes while the window is open and after something here changed a task; Claude's suggestions from `today suggest
// --json` on a light day (lib/suggest.py), which takes seconds and is kept for the day. `rows` (a ListModel) is the view
// picked in the sidebar as one list: a heading per section, its items, and a line for an empty or failed one.
Item {
    id: root
    readonly property string today: Quickshell.shellDir + "/../bin/today"
    readonly property int refreshMs: 3 * 60 * 1000
    readonly property int overviewMax: 6        // items a section shows in the whole day's view; its own view has all
    // The apps' commands by their full path: the compositor that started us may not have ~/.local/bin in its PATH
    function bin(name) { return Quickshell.env("HOME") + "/.local/bin/" + name }

    // The sections in the order of the review: the day's fixed points, what to do, then what came in
    readonly property var sections: [
        { key: "events", name: "Calendar", glyph: "calendar", none: "No events today" },
        { key: "tasks", name: "Tasks", glyph: "list-checks", none: "Nothing due today" },
        { key: "needs", name: "Needs you", glyph: "hand", none: "Nothing waits for you" },
        { key: "suggest", name: "Claude suggests", glyph: "sparkles", none: "" },
        { key: "mail", name: "Mail", glyph: "mail", none: "No unread mail" },
        { key: "inbox", name: "Inbox", glyph: "mailbox", none: "Nothing new in Inbox" },
        { key: "sessions", name: "Sessions", glyph: "bot", none: "No session waits for you" }
    ]
    property var data: null                      // today show --json
    property var suggestions: null               // today suggest --json, or what show kept for the day
    property bool suggesting: false
    property bool loading: false
    property string error: ""
    property string view: "all"                  // "all", or a section's key
    property int index: -1                       // the picked row in rows (never a heading)
    readonly property ListModel rows: ListModel {}
    readonly property var current: index >= 0 && index < rows.count ? rows.get(index) : null
    signal changed()                             // a task done, a day set: the toast says so

    // The sections there are: a source not installed has none; suggestions only on a light day or once made
    readonly property var shown: !data ? [] : sections.filter(s => s.key === "suggest"
        ? (data.light && data.settings && data.settings.suggest) || (suggestions && (suggestions.suggestions || []).length)
        : (data.sources || []).indexOf(s.key) >= 0)
    function count(key) {
        if (!data || !data.counts) return 0
        if (key === "suggest") return suggestions ? (suggestions.suggestions || []).length : 0
        return data.counts[key] || 0
    }

    function reload() { if (!showProc.running) { loading = true; showProc.running = true } }
    function suggest(force) {
        if (suggestProc.running) return
        suggesting = true
        suggestProc.command = [today, "suggest", "--json"].concat(force ? ["--force"] : [])
        suggestProc.running = true
    }
    Process {
        id: showProc
        command: [root.today, "show", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                root.loading = false
                try { root.data = JSON.parse(text) } catch (e) { root.error = "Couldn't read the day: " + e; return }
                root.error = ""
                if (root.data.suggestions) root.suggestions = root.data.suggestions
                // A light day without today's suggestions yet: ask (the invitation may have asked already: one answer)
                else if (root.data.light && root.data.settings.suggest && !root.suggesting) root.suggest(false)
                root.build()
            }
        }
        onExited: code => { if (code !== 0) { root.loading = false; root.error = "today show failed (" + code + ")" } }
    }
    Process {
        id: suggestProc
        stdout: StdioCollector {
            onStreamFinished: {
                root.suggesting = false
                try { root.suggestions = JSON.parse(text) } catch (e) { return }
                root.build()
            }
        }
        onExited: code => { root.suggesting = false; root.build() }
    }
    Timer { interval: root.refreshMs; repeat: true; running: true; onTriggered: root.reload() }
    Component.onCompleted: reload()

    // --- the rows ---------------------------------------------------------------------------------------------------
    function hhmm(iso) { return iso && iso.length > 10 ? Regional.time(iso.slice(11, 16)) : "" }
    function items(key) {
        const d = data
        if (key === "events") return (d.events || []).map(e => ({
            title: e.title, when: e.all_day ? "All day" : hhmm(e.start),
            detail: [e.calendar_name, e.location].filter(x => x).join(" · "), dot: e.color || "",
            dim: !e.all_day && e.end && e.end.slice(0, 16) < d.now, act: { kind: "event", cal: e.calendar, uid: e.uid, day: d.date, meeting: e.meeting } }))
        if (key === "tasks") return (d.tasks || []).map(t => ({
            title: t.title, detail: t.list + " · #" + t.number, act: { kind: "task", task: t.number } }))
        if (key === "needs") return (d.needs || []).map(t => ({
            title: t.title, tone: t.state === "waiting" ? "accent" : "",
            detail: (t.state === "waiting" ? "Waits for you: " + t.why : t.state === "plan" ? "A plan to accept" : "Ready to look at")
                    + " · #" + t.number,
            act: { kind: "task", task: t.number } }))
        if (key === "suggest") return ((suggestions || {}).suggestions || []).map(x => ({
            title: x.title, detail: x.why + " · #" + x.task, act: { kind: "suggest", task: x.task, due: x.due } }))
        if (key === "mail") return ((d.mail || {}).threads || []).map(m => ({
            title: m.subject || "(no subject)", when: Regional.relative(m.date || ""), detail: m.authors,
            act: { kind: "mail", id: m.message } }))
        if (key === "inbox") return ((d.inbox || {}).messages || []).map(m => ({
            title: m.title, when: Regional.relative(m.at || ""), detail: m.from, act: { kind: "inbox", id: m.id } }))
        if (key === "sessions") return (d.sessions || []).map(s => ({
            title: s.name,
            detail: s.status === "asking" ? "Asks you something" : s.status === "waiting" ? "Waiting for you" : "Done",
            tone: s.status === "asking" ? "accent" : s.status === "done" ? "ok" : "",
            act: { kind: "session", task: s.task, window: s.window } }))
        return []
    }
    // A line under the heading: what is happening, what went wrong, or that there is nothing
    function note(s, n) {
        const err = data.errors && data.errors[s.key]
        if (err) return { text: "Couldn't read it: " + err, tone: "danger" }
        if (s.key === "suggest") {
            const g = suggestions || {}
            if (suggesting) return { text: "Claude is looking at your open tasks…", tone: "" }
            if (g.state === "failed") return { text: "Claude couldn't suggest: " + (g.error || "") + " (r asks again)", tone: "danger" }
            if (g.state === "no-access") return { text: g.error, tone: "warning" }
            if (!n && g.state === "ready") return { text: "Nothing to suggest from your open tasks", tone: "" }
            return null
        }
        if (s.key === "mail" && data.mail && data.mail.total > n && n) return { text: (data.mail.total - n) + " more in Mail", tone: "" }
        if (s.key === "inbox" && data.inbox && data.inbox.unread > n && n) return { text: (data.inbox.unread - n) + " more in Inbox", tone: "" }
        return n ? null : { text: s.none, tone: "" }
    }
    function build() {
        const keep = current ? current.title : ""
        rows.clear()
        if (!data) return
        for (const s of shown) {
            if (view !== "all" && view !== s.key) continue
            const all = items(s.key)
            const cut = view === "all" && all.length > overviewMax + 1
            const list = cut ? all.slice(0, overviewMax) : all
            rows.append({ kind: "head", section: s.key, title: s.name, glyph: s.glyph, when: "", detail: "",
                          count: count(s.key), dot: "", tone: "", dim: false, act: "" })
            for (const it of list)
                rows.append({ kind: "item", section: s.key, title: it.title || "", glyph: "", when: it.when || "",
                              detail: it.detail || "", count: 0, dot: it.dot || "", tone: it.tone || "",
                              dim: !!it.dim, act: JSON.stringify(it.act) })
            // The whole day keeps each part short: the rest is a key away (its place in the sidebar)
            const total = s.key === "mail" ? data.mail.total : s.key === "inbox" ? data.inbox.unread : all.length
            const n = !cut ? note(s, list.length)
                : total > all.length ? { text: (total - list.length) + " more in " + s.name, tone: "" }
                : { text: (total - list.length) + " more: " + (shown.indexOf(s) + 2) + " shows them all", tone: "" }
            if (n) rows.append({ kind: "note", section: s.key, title: n.text, glyph: "", when: "", detail: "", count: 0,
                                 dot: "", tone: n.tone, dim: false, act: "" })
        }
        // The same row picked again after a refresh, else the first item
        let i = -1
        for (let r = 0; r < rows.count; r++) {
            if (rows.get(r).kind !== "item") continue
            if (i < 0) i = r
            if (keep && rows.get(r).title === keep) { i = r; break }
        }
        index = i
    }
    onViewChanged: build()

    function selectable(i) { return i >= 0 && i < rows.count && rows.get(i).kind === "item" }
    function pick(i) { if (selectable(i)) index = i }
    // j k: the next item past headings and notes
    function step(d) {
        let i = index < 0 ? (d > 0 ? -1 : rows.count) : index
        for (i += d; i >= 0 && i < rows.count; i += d) if (selectable(i)) { index = i; return }
    }
    function ends(last) {
        for (let k = 0; k < rows.count; k++) {
            const i = last ? rows.count - 1 - k : k
            if (selectable(i)) { index = i; return }
        }
    }

    // --- what a row does ----------------------------------------------------------------------------------------------
    function act(i) {
        const r = i >= 0 && i < rows.count ? rows.get(i) : null
        return r && r.act ? JSON.parse(r.act) : null
    }
    function open(i) {
        const a = act(i)
        if (!a) return
        if (a.kind === "event") Quickshell.execDetached([bin("calendar"), "open-event", a.cal, a.uid, a.day])
        else if (a.kind === "task" || a.kind === "suggest") Quickshell.execDetached([bin("tasks"), "task", String(a.task)])
        else if (a.kind === "mail") Quickshell.execDetached(a.id ? [bin("nightmail"), "show", a.id] : [bin("nightmail")])
        else if (a.kind === "inbox") Quickshell.execDetached([bin("inbox"), "show", a.id])
        else if (a.kind === "session") {
            if (a.task) Quickshell.execDetached([bin("tasks"), "task", String(a.task)])
            else if (/^0x/.test(a.window)) Quickshell.execDetached(["hyprctl", "dispatch", 'hl.dsp.focus({ window = "address:' + a.window + '" })'])
            else Quickshell.execDetached([bin("tasks")])   // a project manager's (window task-…) lives in Tasks
        }
    }
    function join(i) {
        const a = act(i)
        if (a && a.meeting) Quickshell.execDetached(["xdg-open", a.meeting])
        return !!(a && a.meeting)
    }
    // Ctrl D: a task done (Claude's own wait for your Done in Tasks); t: a suggestion due today
    function taskCmd(argv, said) {
        cmdProc.said = said
        cmdProc.command = argv
        cmdProc.running = true
    }
    Process {
        id: cmdProc
        property string said: ""
        stderr: StdioCollector { id: cmdErr }
        onExited: code => { root.changed(code === 0 ? cmdProc.said : (cmdErr.text.trim() || "It didn't go")); root.reload() }
    }
    function done(i) {
        const a = act(i)
        if (!a || (a.kind !== "task" && a.kind !== "suggest")) return false
        taskCmd([bin("tasks"), "done", String(a.task)], "#" + a.task + " done")
        return true
    }
    // w: off today, as Tasks' w moves a due (the menu's pick: tomorrow, mon, +7d, or "" for no day)
    function isTask(i) { const a = act(i); return !!a && (a.kind === "task" || a.kind === "suggest") }
    function moveDue(i, when, said) {
        const a = act(i)
        if (!a) return
        taskCmd([bin("tasks"), "edit", String(a.task)].concat(when ? ["--due", when] : ["--no-due"]), "#" + a.task + ": " + said)
    }
    function forToday(i) {
        const a = act(i)
        if (!a || (a.kind !== "suggest" && a.kind !== "task")) return false
        taskCmd([bin("tasks"), "edit", String(a.task), "--due", "today"], "#" + a.task + " is for today")
        return true
    }
}
