import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "kit/PlainLine.js" as PlainLine

// What Today shows: the day's review from `today show --json` (lib/gather.py), read on opening, on ⌘R, every few
// minutes while the window is open and after something here changed a task; Claude's suggestions from `today suggest
// --json` on a quiet day (lib/suggest.py; light in its JSON), which takes seconds and is kept for the day. `rows` (a ListModel) is the view
// picked in the sidebar as one list: a heading per section, its items, and a line for an empty or failed one.
Item {
    id: root
    readonly property string today: Quickshell.shellDir + "/../bin/today"
    readonly property int refreshMs: 3 * 60 * 1000
    readonly property int overviewMax: 5        // items a card shows in Overview's grid; its own view has all
    // The apps' commands by their full path: the compositor that started us may not have ~/.local/bin in its PATH
    // (TODAY_APPS_BIN: a test's stand-ins instead, so opening an app in a test window opens nothing on the desktop)
    function bin(name) { return (Quickshell.env("TODAY_APPS_BIN") || Quickshell.env("HOME") + "/.local/bin") + "/" + name }

    // The sections in the order of the review: the day's fixed points, what to do, then what came in
    readonly property var sections: [
        { key: "events", name: "Calendar", glyph: "calendar", none: "No events today" },
        { key: "tasks", name: "Tasks", glyph: "list-checks", none: "Nothing due today" },
        { key: "needs", name: "Needs you", glyph: "hand", none: "Nothing waits for you" },
        { key: "quick", name: "Quick tasks", glyph: "zap", none: "Nothing to come back to" },
        { key: "suggest", name: "Claude suggests", glyph: "sparkles", none: "" },
        { key: "mail", name: "Mail", glyph: "mail", none: "No unread mail" },
        { key: "inbox", name: "Inbox", glyph: "mailbox", none: "Nothing new in Inbox" },
        { key: "sessions", name: "Sessions", glyph: "bot", none: "No session waits for you" }
    ]
    property var data: null                      // today show --json
    property var suggestions: null               // today suggest --json, or what show kept for the day
    property bool suggesting: false
    // Asked for with r: the part stays then, on a day that isn't light too, whatever the answer is (#5687)
    property bool asked: false
    readonly property bool suggestOn: !!(data && data.settings && data.settings.suggest)
    property bool loading: false
    property string error: ""
    property string view: "all"                  // "all", or a section's key
    property int index: -1                       // the picked row in rows (never a heading)
    readonly property ListModel rows: ListModel {}
    // Overview's cards (ReviewList's grid): one per section, its heading, items and last line as a range of rows
    property var cards: []
    // The same rows as plain objects, which the rows' items read: a ListModel row's object dies with rows.clear(),
    // while a delegate on its way out still reads it
    property var rowData: []
    readonly property var current: index >= 0 && index < rows.count ? rows.get(index) : null
    signal built()                               // rows made anew: TodayKeep puts the picked one back
    signal changed(string said)                  // a task done, a day set: the toast says so (said: its words)

    // The sections there are: a source not installed has none; suggestions only on a light day, once asked for or once made
    readonly property var shown: !data ? [] : sections.filter(s => s.key === "suggest"
        ? (suggestOn && (data.light || asked)) || (suggestions && (suggestions.suggestions || []).length)
        : (data.sources || []).indexOf(s.key) >= 0)
    function count(key) {
        if (!data || !data.counts) return 0
        if (key === "suggest") return suggestions ? (suggestions.suggestions || []).length : 0
        return data.counts[key] || 0
    }

    function reload() { if (!showProc.running) { loading = true; showProc.running = true } }
    // After a change to the settings: a reading under way may have begun before it, so that one is passed over and another made
    property bool again: false
    // While the settings are open, a day that turns quiet on the way through the choices asks Claude nothing; missed: it would have
    property bool held: false
    property bool missed: false
    function reread() { if (showProc.running) again = true; else reload() }
    function suggest(force) {
        if (force) asked = true
        if (suggestProc.running) return
        suggesting = true
        suggestProc.command = [today, "suggest", "--json"].concat(force ? ["--force"] : [])
        suggestProc.running = true
        build()      // "Claude is looking…" at once
    }
    Process {
        id: showProc
        command: [root.today, "show", "--json"]
        onRunningChanged: if (!running && root.again) Qt.callLater(() => { root.again = false; root.reload() })
        stdout: StdioCollector {
            onStreamFinished: {
                if (root.again) return
                root.loading = false
                try { root.data = JSON.parse(text) } catch (e) { root.error = "Couldn't read the day: " + e; return }
                root.error = ""
                if (root.data.suggestions) root.suggestions = root.data.suggestions
                // A light day without today's suggestions yet: ask (the invitation may have asked already: one answer)
                else if (root.data.light && root.suggestOn && !root.suggesting) { root.missed = root.held; if (!root.held) root.suggest(false) }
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
    // A task added on the phone has no number until a computer gives it one (#5246): its line leaves the number out,
    // and Ctrl D, t and w reach it by its UID (tasks done/edit take either); ⏎ opens Tasks, as `tasks task` takes
    // only a number. `said` names it in the toast.
    function numbered(n) { return n ? "#" + n : "" }
    function taskAct(t) {
        return { kind: "task", task: t.number ? String(t.number) : (t.id || ""), number: t.number || 0,
                 said: t.number ? "#" + t.number : "\u201c" + t.title + "\u201d" }
    }
    function hhmm(iso) { return iso && iso.length > 10 ? Regional.time(iso.slice(11, 16)) : "" }
    function items(key) {
        const d = data
        if (key === "events") return (d.events || []).map(e => ({
            title: e.title, when: e.all_day ? "All day" : hhmm(e.start),
            detail: [e.calendar_name, e.location].filter(x => x).join(" · "), dot: e.color || "",
            dim: !e.all_day && e.end && e.end.slice(0, 16) < d.now, act: { kind: "event", cal: e.calendar, uid: e.uid, day: d.date, meeting: e.meeting } }))
        if (key === "tasks") return (d.tasks || []).map(t => ({
            title: t.title, detail: [t.list, numbered(t.number)].filter(x => x).join(" · "), act: taskAct(t) }))
        if (key === "needs") return (d.needs || []).map(t => ({
            title: t.title, tone: t.state === "waiting" ? "accent" : "",
            detail: (t.state === "waiting" ? "Waits for you: " + PlainLine.line(t.why) : t.state === "plan" ? "A plan to accept" : "Ready to look at")
                    + (t.number ? " · #" + t.number : ""),
            act: taskAct(t) }))
        // Quick tasks (#4493): ⏎ opens the very thing (tasks quick open), which leaves it there. Its icon is the one the sessions bar shows (#4518)
        if (key === "quick") return (d.quick || []).map(x => ({
            title: x.title, detail: x.source, glyph: Icons.map[x.icon] !== undefined ? x.icon : x.kind === "step" ? "list-checks" : "bell",
            act: { kind: "quick", id: x.id } }))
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
        // Mail and Inbox bring only their newest few (gather.py's MAIL_MAX, INBOX_MAX): the rest is a row that opens
        // the app, picked and opened as Show all is (#4459)
        if (s.key === "mail" && data.mail && data.mail.total > n && n)
            return { text: (data.mail.total - n) + " more in Mail", tone: "", act: { kind: "mail" } }
        if (s.key === "inbox" && data.inbox && data.inbox.unread > n && n)
            return { text: (data.inbox.unread - n) + " more in Inbox", tone: "", act: { kind: "inbox" } }
        return n ? null : { text: s.none, tone: "" }
    }
    function build() {
        const keep = current ? current.title : ""
        rows.clear()
        const made = [], plain = []
        const add = o => { plain.push(o); rows.append(o) }
        if (!data) { cards = made; rowData = plain; return }
        for (const s of shown) {
            if (view !== "all" && view !== s.key) continue
            const all = items(s.key)
            // Overview shows each part as a card of the same few rows (Jari 5.12.); its heading or Show all, all
            const cut = view === "all" && all.length > overviewMax
            const list = cut ? all.slice(0, overviewMax) : all
            const first = rows.count
            add(row("head", s.key, { title: s.name, glyph: s.glyph, count: count(s.key) }))
            for (const it of list) add(row("item", s.key, it))
            // A source that failed has no part in data, only its error: note() says it in the card (#4520)
            const total = s.key === "mail" ? (data.mail || {}).total : s.key === "inbox" ? (data.inbox || {}).unread : all.length
            const n = cut ? null : note(s, list.length)
            if (cut) add(row("more", s.key, { title: "Show all " + total, act: { kind: "view", key: s.key } }))
            else if (n) add(row(n.act ? "more" : "note", s.key, { title: n.text, tone: n.tone, act: n.act }))
            made.push({ key: s.key, name: s.name, count: count(s.key), first: first, last: rows.count - 1 })
        }
        rowData = plain
        cards = made
        // The same row picked again after a refresh, else the first item
        let i = -1
        for (let r = 0; r < rows.count; r++) {
            if (rows.get(r).kind !== "item") continue
            if (i < 0) i = r
            if (keep && rows.get(r).title === keep) { i = r; break }
        }
        index = i
        built()
    }
    onViewChanged: build()

    // One row of the model, its roles all there (a ListModel takes its roles from the first row)
    function row(kind, section, it) {
        return { kind: kind, section: section, title: it.title || "", when: it.when || "", detail: it.detail || "",
                 count: it.count || 0, dot: it.dot || "", glyph: it.glyph || "", tone: it.tone || "", dim: !!it.dim,
                 act: it.act ? JSON.stringify(it.act) : "" }
    }
    // Items, a card's Show all and a part's "N more in …" are picked; headings and notes aren't
    function selectable(i) { return i >= 0 && i < rows.count && (rows.get(i).kind === "item" || rows.get(i).kind === "more") }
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
        if (a.kind === "view") view = a.key
        else if (a.kind === "event") Quickshell.execDetached([bin("calendar"), "open-event", a.cal, a.uid, a.day])
        else if (a.kind === "task" && !a.number) Quickshell.execDetached([bin("tasks")])
        else if (a.kind === "task" || a.kind === "suggest") Quickshell.execDetached([bin("tasks"), "task", String(a.task)])
        else if (a.kind === "quick") Quickshell.execDetached([bin("tasks"), "quick", "open", a.id])
        else if (a.kind === "mail") Quickshell.execDetached(a.id ? [bin("nightmail"), "show", a.id] : [bin("nightmail")])
        else if (a.kind === "inbox") Quickshell.execDetached(a.id ? [bin("inbox"), "show", a.id] : [bin("inbox")])
        else if (a.kind === "session") {
            if (a.task) Quickshell.execDetached([bin("tasks"), "task", String(a.task)])
            // Only an address: the window comes from the bus, and a quote would end the Lua string (#4796)
            else if (/^0x[0-9a-fA-F]+$/.test(a.window || "")) Quickshell.execDetached(["hyprctl", "dispatch", 'NIGHTDRIVE_RAISE("address:' + a.window + '")'])
            else Quickshell.execDetached([bin("tasks")])   // a project manager's (window task-…) lives in Tasks
        }
    }
    // Ctrl D: a task done (Claude's own wait for your Done in Tasks); t: a suggestion due today. One at a time, in
    // turn: a second while the first ran was dropped and the first's toast said the second's words (#4796)
    property var cmdQueue: []
    function taskCmd(argv, said) {
        cmdQueue.push({ argv: argv, said: said })
        runNext()
    }
    function runNext() {
        if (cmdProc.running || !cmdQueue.length) return
        const c = cmdQueue.shift()
        cmdProc.said = c.said
        cmdProc.command = c.argv
        cmdProc.running = true
    }
    Process {
        id: cmdProc
        property string said: ""
        // The window's changes are the user's, even when it was started from a Claude session's shell and has its
        // CLAUDECODE (signal_emit.by, as Tasks' own window: plugins/tasks/app/Cli.qml)
        environment: ({ NIGHTDRIVE_TASKS_BY: "user" })
        stderr: StdioCollector { id: cmdErr }
        onExited: code => {
            root.changed(code === 0 ? cmdProc.said : (cmdErr.text.trim() || "It didn't go"))
            if (root.cmdQueue.length) Qt.callLater(root.runNext)
            else root.reload()
        }
    }
    function done(i) {
        const a = act(i)
        if (!a || (a.kind !== "task" && a.kind !== "suggest") || !a.task) return false
        taskCmd([bin("tasks"), "done", String(a.task)], label(a) + " done")
        return true
    }
    // w: off today, as Tasks' w moves a due (the menu's pick: tomorrow, mon, +7d, or "" for no day)
    function isTask(i) { const a = act(i); return !!a && (a.kind === "task" || a.kind === "suggest") && !!a.task }
    function label(a) { return a.said || "#" + a.task }
    // By the task's number or UID, taken as the menu opened: the review may be built again meanwhile, and a row's index
    // then is another task's (#4796)
    function moveDue(a, when, said) {
        if (!a || !a.task) return
        taskCmd([bin("tasks"), "edit", String(a.task)].concat(when ? ["--due", when] : ["--no-due"]), label(a) + ": " + said)
    }
    function forToday(i) {
        const a = act(i)
        if (!a || (a.kind !== "suggest" && a.kind !== "task") || !a.task) return false
        taskCmd([bin("tasks"), "edit", String(a.task), "--due", "today"], label(a) + " is for today")
        return true
    }
}
