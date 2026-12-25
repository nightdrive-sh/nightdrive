import QtQuick
import Quickshell
import Quickshell.Io

// What Logs shows: the sources (`logs sources --json`), and the open one's entries from one `logs show SOURCE -f --json`
// (lib/cli.py), which gives the last LOAD entries and then follows, one entry a line. Every entry is kept in `all`, at
// most CAP of them so a busy source doesn't grow the window without end; `shown` (a ListModel, so a new row doesn't
// rebuild the list) holds the ones the filter lets through: the least level and the words. The filter is applied here
// rather than by the command, so changing it is instant and doesn't lose what came while following. A signal's
// rule.fired goes under the signal that fired it (its data.parent is the signal's id), as `child`.
Item {
    id: root
    // bin/logs beside app/: it runs lib/cli.py with this machine's python
    readonly property string logs: Quickshell.shellDir + "/../bin/logs"
    readonly property int load: 1000            // entries asked for when a source opens
    readonly property int cap: 5000             // kept in memory per source; the oldest go first
    readonly property var levels: ["debug", "info", "notice", "warning", "error", "critical"]

    property var sources: []                    // [{ id, title, group, kind, added?, missing?, denied?, running?, alert? }]
    property string source: ""                  // the open one's id
    // A source not in the list (`logs open file:…` of a file never added) is still named, from its id
    readonly property var current: !source ? null : sources.find(s => s.id === source) || made(source)
    function made(id) {
        const kind = id.split(":")[0]
        if (kind === "ssh") return { id: id, kind: "ssh", title: id.slice(4) }
        if (kind === "file") return { id: id, kind: "file", title: id.replace(/.*\//, ""), path: id.slice(5) }
        return { id: id, kind: kind, title: id.slice(kind.length + 1) || id }
    }
    // Several units or topics in one list: each row says whose it is
    readonly property bool mixed: /^(ssh:[^:]+:)?journal:(user|system)$/.test(source) || source.startsWith("signals")
    property var all: []                        // every entry of the open source, oldest first, each with its n
    property int seq: 0
    readonly property ListModel shown: ListModel {}
    property string level: "debug"              // the least level shown
    property string words: ""
    property int index: -1                      // the picked row in shown; -1: none
    // Marked rows (#4433), by their n so a filter or a rebuild keeps them: what c, Inspect with Claude and Send to
    // Claude act on instead of the picked row. anchorN is where a ⇧-click's span starts
    property var marks: ({})
    readonly property int markCount: Object.keys(marks).length
    property int anchorN: -1
    property bool following: true               // the list keeps to its end as entries come
    property int unseen: 0                      // entries that came while not following
    property bool loading: false                // the first entries haven't come yet
    property string error: ""
    signal added()                              // rows came at the end (the list follows them)

    function rank(l) { return Math.max(0, levels.indexOf(l)) }
    function matches(e) {
        if (rank(e.level) < rank(level)) return false
        if (!words) return true
        const w = words.toLowerCase()
        return [e.message, e.unit, e.topic, e.trace].some(t => t && String(t).toLowerCase().indexOf(w) >= 0)
    }
    // A program's colours (hyprpolkitagent's [1;32mDEBUG) mean nothing here: taken out of what is shown and copied
    function plain(t) { return t ? String(t).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "") : "" }
    // An entry as one row of the ListModel: its roles flat, so the delegate reads them as properties
    function row(e) {
        const t = e.time || ""
        return { n: e.n, time: t.slice(11, 19), day: t.slice(0, 10), level: e.level, who: e.unit || e.topic || "",
                 message: plain(e.message), trace: plain(e.trace), open: false,
                 child: !!(e.data && e.data.parent), parentId: e.data && e.data.parent || "",
                 sigId: e.data && e.data.id || "" }
    }

    // --- Sources
    function refreshSources() { sourcesProc.running = true }
    Process {
        id: sourcesProc
        command: [root.logs, "sources", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.sources = JSON.parse(text).sources || [] } catch (e) { return }
                if (!root.source && root.sources.length) root.open(root.sources.find(s => s.id === "journal:user") ? "journal:user" : root.sources[0].id)
            }
        }
    }
    Component.onCompleted: refreshSources()

    // --- The open source
    function open(id) {
        if (!id) return
        stopping = proc.running             // its exit is ours, not an error to show
        proc.running = false
        source = id; all = []; seq = 0; shown.clear(); index = -1; unseen = 0; error = ""; following = true
        marks = ({}); anchorN = -1
        loading = true; pending = []
        later.restart()
    }
    function reload() { open(source) }
    // The old process is told to stop first; the new one starts a moment later, once it has
    Timer { id: later; interval: 60; onTriggered: { proc.command = [root.logs, "show", root.source, "-n", String(root.load), "-f", "--json"]; proc.running = true } }

    property bool stopping: false
    // Lines come in bursts (the first LOAD at once): kept and added a few times a second, not one by one
    property var pending: []
    Timer { id: settle; interval: 80; onTriggered: root.take() }
    Process {
        id: proc
        environment: ({ LOGS_WINDOW: "1" })     // it ends with the window, a crashed one too (cli.py end_together)
        stdout: SplitParser {
            onRead: line => {
                let e
                try { e = JSON.parse(line) } catch (err) { return }
                if (e.source !== root.source) return       // the last of a source left behind
                root.pending.push(e)
                if (!settle.running) settle.start()
            }
        }
        stderr: StdioCollector { id: errOut }
        onExited: code => {
            if (root.stopping) { root.stopping = false; return }
            root.loading = false
            if (code) root.error = errOut.text.trim().split("\n").pop() || "logs show ended (" + code + ")"
        }
    }
    // The first burst is in once a moment passes with nothing more: loading ends even on an empty source
    Timer { interval: 1500; running: root.loading && !settle.running; onTriggered: root.loading = false }

    function take() {
        const got = pending
        pending = []
        if (!got.length) return
        loading = false
        for (const e of got) { e.n = ++seq; all.push(e) }
        allChanged()                            // push() alone doesn't tell: the empty list's "Nothing matches" read 0
        if (all.length > cap + 500) {           // trimmed in steps, so the list is rebuilt seldom
            all = all.slice(all.length - cap)
            if (markCount) {                    // marks on the entries that went, gone too
                const m = {}
                for (const e of all) if (marks[e.n] === true) m[e.n] = true
                marks = m
            }
            return rebuild()
        }
        let came = 0
        for (const e of got) if (matches(e)) { place(row(e)); came++ }
        if (!following) unseen += came
        if (came) added()
    }

    // A row at the end, or a rule.fired under its signal (after the signal's other children)
    function place(r) {
        if (r.child) {
            for (let i = shown.count - 1, seen = 0; i >= 0 && seen < 500; i--, seen++) {
                if (shown.get(i).sigId !== r.parentId) continue
                let at = i + 1
                while (at < shown.count && shown.get(at).child) at++
                shown.insert(at, r)
                if (index >= at) index++
                return
            }
        }
        shown.append(r)
    }

    // The filter changed, or old entries went: the rows again, the picked one kept where it still shows
    function rebuild() {
        const keep = index >= 0 && index < shown.count ? shown.get(index).n : -1
        const rows = [], at = {}
        for (const e of all) {
            if (!matches(e)) continue
            const r = row(e)
            const p = r.child ? at[r.parentId] : undefined
            if (p !== undefined) {
                let i = p + 1
                while (i < rows.length && rows[i].child) i++
                rows.splice(i, 0, r)
                for (const k in at) if (at[k] >= i) at[k]++
            } else rows.push(r)
            if (r.sigId) at[r.sigId] = rows.indexOf(r)
        }
        shown.clear()
        shown.append(rows)
        index = keep < 0 ? -1 : rows.findIndex(r => r.n === keep)
        unseen = 0
        added()
    }
    onLevelChanged: rebuild()
    onWordsChanged: rebuild()

    function entry(i) {
        if (i < 0 || i >= shown.count) return null
        const n = shown.get(i).n
        return all.find(e => e.n === n) || null
    }
    // A row as text, as `logs show` prints it: time, level, unit or topic, message, then its trace
    function text(i) {
        const e = entry(i)
        if (!e) return ""
        const head = [(e.time || "").replace("T", " ").slice(0, 23), e.level.toUpperCase(), e.unit || e.topic || ""]
        return head.filter(s => s).join("  ") + "  " + plain(e.message) + (e.trace ? "\n" + plain(e.trace) : "")
    }
    // --- Marks (shell.qml's keys and EntryRow's clicks; the kit's select: s ⇧↑ ⇧↓ ⌘A, Esc lets go)
    function nAt(i) { return i >= 0 && i < shown.count ? shown.get(i).n : -1 }
    function setMark(i, on) {
        const n = nAt(i)
        if (n < 0) return
        const m = Object.assign({}, marks)
        if (on) m[n] = true; else delete m[n]
        marks = m
    }
    function toggleMark(i) { setMark(i, marks[nAt(i)] !== true); anchorN = nAt(i) }
    // ⇧-click: the rows from the anchor (else the picked row) to i, in place of the marks before; add keeps them
    function markTo(i, add) {
        let a = -1
        for (let j = 0; anchorN >= 0 && j < shown.count; j++) if (shown.get(j).n === anchorN) { a = j; break }
        if (a < 0) a = index >= 0 ? index : i
        const m = add ? Object.assign({}, marks) : {}
        for (let j = Math.min(a, i); j <= Math.max(a, i); j++) m[nAt(j)] = true
        marks = m
        anchorN = nAt(a)
        index = i
    }
    function markAll() { const m = {}; for (let i = 0; i < shown.count; i++) m[nAt(i)] = true; marks = m }
    function clearMarks() { marks = ({}); anchorN = -1 }
    // The rows an action is for: the marked ones in sight, in their order, else the picked one, else the newest
    function chosen() {
        const out = []
        if (markCount) for (let i = 0; i < shown.count; i++) if (marks[shown.get(i).n] === true) out.push(i)
        if (out.length) return out
        const t = index >= 0 ? index : shown.count - 1
        return t >= 0 ? [t] : []
    }

    function toggle(i) { if (i >= 0 && i < shown.count && shown.get(i).trace) shown.setProperty(i, "open", !shown.get(i).open) }
    function pick(i) { index = Math.max(-1, Math.min(shown.count - 1, i)) }

    // `logs open SOURCE --at TIME`: the row at that time, or the first after it
    function at(time) {
        if (!time) return
        const t = Date.parse(time)
        for (let i = 0; i < shown.count; i++) {
            const e = entry(i)
            if (e && Date.parse(e.time) >= t) { following = false; index = i; return }
        }
    }

    // logs alert add / remove: the open source's errors as log.error signals, or not
    function setAlert(on, then) { run(["alert", on ? "add" : "remove", source], then) }

    // logs add / remove: a file of the user's own
    function addFile(path, then) { run(["add", path], then) }
    function removeFile(path, then) { run(["remove", path], then) }
    function run(args, then) {
        const p = runner.createObject(root, { command: [root.logs].concat(args) })
        p.done = (ok, out) => { refreshSources(); if (then) then(ok, out); p.destroy() }
        p.running = true
    }
    Component {
        id: runner
        Process {
            property var done: null
            stdout: StdioCollector { id: o }
            stderr: StdioCollector { id: er }
            onExited: code => done(code === 0, (code === 0 ? o.text : er.text).trim())
        }
    }
}
