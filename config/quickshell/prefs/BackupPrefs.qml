import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// This computer's backup (#1615; docs/backup.md, config/backup): whether it works, when it last did and where it goes, a
// run started now, the daily one's switch, and two lists: the backups kept and the files that couldn't be read. What is
// wrong and what to do about it comes in words from `nightdrive backup status --json` (config/backup/lib/overview.py).
// Nothing here waits for the network: the status reads this computer's files, and the kept backups are the list the last
// run left (asked from the repository only when there is none yet).
Scope {
    id: p
    property bool active: false             // it shows: read again and again, closer while something runs
    property var st: ({})                   // nightdrive backup status --json
    property string message: ""             // what a command said when it didn't go through
    property string dailyError: ""          // … and what the daily backup's switch said, on its own row: a run may hide the other
    property var kept: null                 // [snapshot], newest first; null = not read yet
    property string keptError: ""
    property var unread: null               // { count, files } or { error }
    signal changing()                       // something that shows is about to change
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property Times times: Times {}

    readonly property bool seen: st.configured !== undefined
    readonly property bool configured: st.configured === true
    readonly property var running: st.running || null
    // Back up now pressed, and the run not seen yet: the last_try it was pressed at, "" when not waiting
    property string startedAt: ""
    readonly property bool busy: running !== null || startedAt !== ""
    readonly property bool turning: writer.busy
    readonly property var sum: st.summary || ({})
    readonly property var problem: st.problem || null
    readonly property bool alert: problem !== null && problem.alert === true
    // The state at a glance, nothing while not set up
    readonly property string summary: !configured ? "" : running ? "running…"
                                      : alert ? (problem.kind === "stale" ? "out of date" : "failed")
                                      : st.last_ok ? times.when(st.last_ok) : "none yet"
    // … and in a sentence. "The last try failed (today 15:40): …" would split the sentence: when it was goes after it,
    // then what to do
    readonly property string said: {
        if (!problem) return st.last_ok ? count(sum.total_files_processed || 0, "file") + ", " + size(sum.data_added || 0) + " new"
                                        : "The first one starts by itself within a few hours, or now with Back up now"
        const tried = problem.kind !== "stale" && st.last_try ? " (" + times.when(st.last_try) + ")" : ""
        return problem.text.replace(/\.$/, "") + tried + (problem.advice ? ". " + problem.advice : "")
    }
    // What the run does now: "Going through 12.3 GB of 73.3 GB". restic counts the files as it goes, so the total grows
    // at first; a percentage only once there is something to count
    readonly property string doing: !running ? "Starting…"
        : running.what === "prune" ? "Backed up. Letting go of the old ones, and freeing their space"
        : running.what === "check" ? "Reading part of the backup back, to check it"
        : running.total_bytes ? "Going through " + size(running.bytes_done) + " of " + size(running.total_bytes) : "Starting…"
    readonly property string progress: !busy ? "" : running && running.percent !== undefined && running.what === "backup" ? running.percent + " %" : "running…"
    readonly property bool daily: st.timer === "on"
    readonly property string dailySaid: dailyError !== "" ? dailyError : daily ? (st.next_run && !busy ? "Next: " + times.when(st.next_run) : "Once a day, when this computer is on")
        : st.timer === "stopped" ? "Not running, and you didn’t turn it off"
        : st.timer === "unknown" ? "Can’t tell whether it runs (systemd didn’t answer)" : "Off: backups only when you start one"
    readonly property bool local: /^(local:)?\//.test(st.repository || "")

    readonly property string setupSaid: "Every day, encrypted, to a server or a disk of your own"
    readonly property string passwordSaid: "Save the password it shows in your password manager"
    readonly property string excludesSaid: "Caches, the trash, downloaded programs: yours to edit"

    function size(n) {
        const units = ["B", "KB", "MB", "GB", "TB"]
        let i = 0
        while (n >= 1000 && i < units.length - 1) { n /= 1000; i++ }
        return (i === 0 || n >= 100 ? Math.round(n) : n.toFixed(1)) + " " + units[i]
    }
    function count(n, word) { return String(n).replace(/\B(?=(\d{3})+$)/g, " ") + " " + word + (n === 1 ? "" : "s") }
    function home(path) { const h = Quickshell.env("HOME"); return path === h || path.startsWith(h + "/") ? "~" + path.slice(h.length) : path }

    // The kept backups of this computer: [{ id, name, said }], and how many others are in the same place
    readonly property var own: (kept || []).filter(x => x.own).map(x => {
        const s = x.summary || {}
        return { id: x.short_id || x.id.slice(0, 8), name: times.when(x.time),
                 said: x.summary ? count(s.total_files_processed || 0, "file") + ", " + size(s.total_bytes_processed || 0) + " (" + size(s.data_added || 0) + " new)"
                                 : (x.paths || []).map(home).join(", ") }
    })
    readonly property int others: (kept || []).length - own.length
    // The files that couldn't be read: [{ path, name, said }], and how many more there are than the list has
    readonly property var unreadFiles: ((unread || {}).files || []).map(f => ({ path: f.path, name: f.path.split("/").pop(),
        said: home(f.path.replace(/\/[^/]*$/, "") || "/") + " (" + f.error + ")" }))
    readonly property int unreadMore: Math.max(0, ((unread || {}).count || 0) - unreadFiles.length)

    function read() { times.now = new Date(); statusProc.reread() }
    function readKept() { keptError = ""; keptProc.reread() }
    function readUnread() { unreadProc.reread() }
    function setDaily(on) { dailyError = ""; writer.write([bin, "backup", "timer", on ? "on" : "off"]) }
    function start() {
        if (busy) return
        message = ""
        startedAt = st.last_try || "never"
        startWait.restart()
        startProc.running = true
    }
    function openExcludes() { Quickshell.execDetached(["bash", "-c", 'exec xdg-open "$("$1" backup excludes)"', "_", bin]) }
    function last(text, otherwise) { return text.trim().split("\n").pop() || otherwise }

    Timer { interval: p.busy ? 2000 : 5000; repeat: true; running: p.active; onTriggered: { p.times.now = new Date(); statusProc.running = true } }
    // A run that never showed up (it ended between two reads, or didn't start)
    Timer { id: startWait; interval: 15000; onTriggered: { p.changing(); p.startedAt = "" } }
    Sh {
        id: statusProc
        command: [p.bin, "backup", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { return }    // no answer: what was read before stays
            if (writer.busy) return          // a read before the change would move the switch back for a moment
            const unchanged = JSON.stringify(j) === JSON.stringify(p.st)
            if (p.startedAt === "" && unchanged) return
            p.changing()
            if (p.startedAt !== "" && (j.running || (j.last_try || "never") !== p.startedAt)) p.startedAt = ""
            // A run since: what a command said before is old, and would hide how that went
            if (p.seen && (j.last_try !== p.st.last_try || (j.running && !p.st.running))) p.message = ""
            if (!unchanged) p.st = j
        }
    }
    Sh {
        id: startProc
        script: 'set -- "$HOME/.local/bin/nightdrive" backup run --background\n' + Lasting.RUN
        onResult: text => {
            if (exitCode !== 0) { p.changing(); p.startedAt = ""; p.message = p.last(text, "The backup didn’t start") }
            statusProc.reread()
        }
    }
    Writes {
        id: writer
        name: "backup"
        onWritten: (job, text, code) => {
            p.changing()
            if (code !== 0) p.dailyError = p.last(text, "It didn’t change")
            if (!busy) statusProc.reread()
        }
    }
    Sh {
        id: keptProc
        script: '"$HOME/.local/bin/nightdrive" backup snapshots --json --cached'
        onResult: text => {
            p.changing()
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            if (Array.isArray(j)) { p.keptError = ""; p.kept = j.sort((a, b) => p.times.parse(b.time) - p.times.parse(a.time)) }
            else p.keptError = p.last(text, "nightdrive backup gave no answer")
        }
    }
    Sh {
        id: unreadProc
        script: '"$HOME/.local/bin/nightdrive" backup unreadable --json'
        onResult: text => {
            p.changing()
            try { p.unread = JSON.parse(text) } catch (e) { p.unread = { error: p.last(text, "nightdrive backup gave no answer") } }
        }
    }
}
