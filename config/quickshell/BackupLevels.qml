import QtQuick
import Quickshell
import qs.kit

// The launcher's Settings › Backup (#1615; docs/backup.md, config/backup): whether this computer's backup works, when it
// last did and where it goes, Back up now and the daily backup's switch, and two lists under it: the backups kept and
// the files that couldn't be read. What is wrong and what to do about it comes in words from `nightdrive backup status
// --json` (config/backup/lib/overview.py): this file only shows it, so the Settings app (#1833) can use the same.
// The page never waits for the network: the status reads this computer's files, and the kept backups are the list the
// last run left (asked from the repository only when there is none yet). While not set up, its one row asks in a
// terminal (`nightdrive backup setup`), as the password has to be shown and saved there.
// Launcher.qml asks it like its other Levels files. Modelled on HubLevels.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["backup", "backupkept", "backupunread"]
    readonly property var titles: ({ backup: "Settings › Backup", backupkept: "Settings › Backup › Kept backups",
                                     backupunread: "Settings › Backup › Not backed up" })
    readonly property var parents: ({ backup: "settings", backupkept: "backup", backupunread: "backup" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"

    property var st: ({})           // nightdrive backup status --json
    property string message: ""     // what a command said when it didn't go through
    property date now: new Date()   // for "today" and "yesterday", moved on by the timer
    property var kept: null         // [snapshot], newest first; null = not read yet
    property string keptError: ""
    property var unread: null       // {count, files}

    readonly property bool configured: st.configured === true
    readonly property var running: st.running || null
    // Back up now pressed, and the run not seen yet: the last_try it was pressed at, "" when not waiting
    property string startedAt: ""
    readonly property bool busy: running !== null || startedAt !== ""
    readonly property var problem: st.problem || null
    // The Settings row's summary: the state at a glance, nothing while not set up
    readonly property string summary: !configured ? "" : running ? "running…"
                                      : problem && problem.alert ? (problem.kind === "stale" ? "out of date" : "failed")
                                      : st.last_ok ? when(st.last_ok) : "none yet"

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }

    // "2026-12-12T22:43:38+0200" (conf.now) or restic's "….128639261+02:00" as a Date: JavaScript wants the offset's
    // colon and at most milliseconds
    function parse(t) { return new Date(String(t).replace(/(\.\d{3})\d+/, "$1").replace(/([+-]\d\d)(\d\d)$/, "$1:$2")) }
    function day(d) {
        const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 86400000)
        return days === 0 ? "today" : days === -1 ? "yesterday" : days === 1 ? "tomorrow"
             : Regional.format(d, d.getFullYear() === now.getFullYear() ? "day" : "short")
    }
    function when(t) {
        const d = parse(t)
        return isNaN(d) ? "" : day(d) + " " + Regional.format(d, "time")
    }
    function size(n) {
        const units = ["B", "KB", "MB", "GB", "TB"]
        let i = 0
        while (n >= 1000 && i < units.length - 1) { n /= 1000; i++ }
        return (i === 0 || n >= 100 ? Math.round(n) : n.toFixed(1)) + " " + units[i]
    }
    function count(n, word) { return String(n).replace(/\B(?=(\d{3})+$)/g, " ") + " " + word + (n === 1 ? "" : "s") }
    function home(p) { const h = Quickshell.env("HOME"); return p === h || p.startsWith(h + "/") ? "~" + p.slice(h.length) : p }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "backupnow") return busy ? "" : "Enter: back up now"
        if (cur.kind === "backuptimer") return "Enter: on/off"
        if (cur.kind === "backupsetup") return "Enter: open in a terminal"
        if (cur.kind === "backupexcludes") return "Enter: open the file"
        if (cur.kind === "stat" && cur.copy !== undefined) return level === "backupkept" ? "Enter: copy its id" : "Enter: copy"
        return ""
    }
    function opened() { statusProc.reread() }
    function entered(level) {
        message = ""
        now = new Date()
        statusProc.reread()
        if (level === "backupkept") { keptError = ""; keptProc.reread() }
        if (level === "backupunread") unreadProc.reread()
    }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "backup") return { all: rows().map(row) }
        if (level === "backupkept") return { all: keptRows().map(row) }
        if (level === "backupunread") return { all: unreadRows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "backupsetup") {
            launcher.open = false
            Quickshell.execDetached(launcher.term('"$1" backup setup', s.bin))
        } else if (it.kind === "backupexcludes") {
            launcher.open = false
            Quickshell.execDetached(["bash", "-c", 'exec xdg-open "$("$1" backup excludes)"', "_", s.bin])
        } else if (it.kind === "backuptimer") {
            sel()
            message = ""
            timerQueue.run([bin, "backup", "timer", it.switchOn ? "off" : "on"])
        } else if (it.kind === "backupnow") {
            if (busy) return true
            sel()
            message = ""
            startedAt = st.last_try || "never"
            startWait.restart()
            startProc.running = true
        } else return false
        return true
    }

    // What the run does now: "Backing up: 12.3 GB of 73.3 GB". restic counts the files as it goes, so the total grows
    // at first; a percentage only once there is something to count
    function doing() {
        if (!running) return "Starting…"
        if (running.what === "prune") return "Backed up. Letting go of the old ones, and freeing their space"
        if (running.what === "check") return "Reading part of the backup back, to check it"
        return running.total_bytes ? "Going through " + size(running.bytes_done) + " of " + size(running.total_bytes) : "Starting…"
    }

    function rows() {
        if (st.configured === undefined) return [{ kind: "hint", name: "Reading the backup’s state…" }]
        if (!configured) return [
            { kind: "note", name: "Not set up: nothing on this computer is backed up" },
            { kind: "backupsetup", name: "Set up backup…", glyph: "archive",
              sub: "Every day, encrypted, to a server or a disk of your own" },
            { kind: "note", name: "Save the password it shows in your password manager" }
        ]
        const sum = st.summary || {}, alert = problem !== null && problem.alert
        // "The last try failed (today 15:40): …" would split the sentence: when it was goes after it, then what to do
        const tried = problem && problem.kind !== "stale" && st.last_try ? " (" + when(st.last_try) + ")" : ""
        const said = problem ? problem.text.replace(/\.$/, "") + tried + (problem.advice ? ". " + problem.advice : "") : ""
        const r = [
            { kind: "stat", name: "Last backup", glyph: alert ? "circle-alert" : problem ? "cloud-off" : st.last_ok ? "circle-check" : "clock",
              glyphColor: alert ? Theme.danger : undefined,
              summary: st.last_ok ? when(st.last_ok) : "none yet", subMax: 5,
              sub: problem ? said
                 : st.last_ok ? count(sum.total_files_processed || 0, "file") + ", " + size(sum.data_added || 0) + " new"
                 : "The first one starts by itself within a few hours, or now with Back up now" }
        ]
        if (st.repository) r.push({ kind: "stat", name: "Where", glyph: /^(local:)?\//.test(st.repository) ? "hard-drive" : "server",
                                    copy: st.repository, sub: st.repository,
                                    summary: st.repository_size ? size(st.repository_size) : "" })
        if (st.last_check) r.push({ kind: "stat", name: "Last check", glyph: "shield-check", summary: day(parse(st.last_check)) })
        r.push({ kind: "header", name: "Backups" })
        r.push(Object.assign({ kind: "backupnow", name: "Back up now", glyph: "refresh-cw",
                               summary: !busy ? "" : running && running.percent !== undefined && running.what === "backup" ? running.percent + " %" : "running…" },
                             busy ? { sub: doing() } : message !== "" ? { sub: message } : {}))
        const on = st.timer === "on"
        r.push({ kind: "backuptimer", name: "Daily backup", glyph: "calendar-sync", switchOn: on, switchBusy: timerQueue.busy,
                 sub: on ? (st.next_run && !busy ? "Next: " + when(st.next_run) : "Once a day, when this computer is on")
                    : st.timer === "stopped" ? "Not running, and you didn’t turn it off"
                    : st.timer === "unknown" ? "Can’t tell whether it runs (systemd didn’t answer)" : "Off: backups only when you start one" })
        r.push({ kind: "nav", name: "Kept backups", glyph: "history", target: "backupkept",
                 summary: typeof st.snapshots === "number" ? st.snapshots + "" : undefined })
        r.push({ kind: "backupexcludes", name: "What is left out…", glyph: "folder-minus", sub: "Caches, the trash, downloaded programs: yours to edit" })
        if (sum.unreadable) r.push({ kind: "nav", name: "Files that couldn’t be read", glyph: "file-x", target: "backupunread", summary: sum.unreadable + "" })
        r.push({ kind: "note", name: "Getting files back: nightdrive backup restore (docs: Backup)" })
        return r
    }

    function keptRows() {
        if (keptError !== "") return [{ kind: "hint", name: "The list didn’t come" }, { kind: "note", name: keptError }]
        if (kept === null) return [{ kind: "hint", name: "Asking for the list…" }]
        const own = kept.filter(x => x.own), others = kept.length - own.length
        if (!own.length) return [{ kind: "hint", name: "No backups of this computer yet" }]
        const r = own.map(x => {
            const sum = x.summary || {}, id = x.short_id || x.id.slice(0, 8)
            return { kind: "stat", name: when(x.time), glyph: "archive", copy: id, summary: id,
                     sub: x.summary ? count(sum.total_files_processed || 0, "file") + ", " + size(sum.total_bytes_processed || 0)
                                      + " (" + size(sum.data_added || 0) + " new)"
                                    : (x.paths || []).map(home).join(", ") }
        })
        if (others) r.push({ kind: "note", name: "And " + count(others, "backup") + " of other computers in the same place" })
        r.push({ kind: "note", name: "One back as files: nightdrive backup restore ID FOLDER" })
        return r
    }

    function unreadRows() {
        if (unread !== null && unread.error) return [{ kind: "hint", name: "The list didn’t come" }, { kind: "note", name: unread.error }]
        if (unread === null) return [{ kind: "hint", name: "Reading the list…" }]
        const files = unread.files || []
        if (!unread.count) return [{ kind: "hint", name: "The last backup read every file" }]
        if (!files.length) return [{ kind: "hint", name: count(unread.count, "file") + " couldn’t be read, names not saved" },
                                   { kind: "note", name: "The last backup only counted them. The next backup lists them here" }]
        const r = files.map(f => ({ kind: "stat", name: f.path.split("/").pop(), glyph: "file-x", copy: f.path,
                                    sub: home(f.path.replace(/\/[^/]*$/, "") || "/") + " (" + f.error + ")" }))
        if (unread.count > files.length) r.push({ kind: "note", name: "And " + (unread.count - files.length) + " more" })
        r.push({ kind: "note", name: "Not in the backup: another user’s, or gone while it ran" })
        return r
    }

    // Closer while something runs, for its progress
    Timer { interval: s.busy ? 2000 : 5000; repeat: true; running: s.shown; onTriggered: { s.now = new Date(); statusProc.running = true } }
    // A run that never showed up (it ended between two reads, or didn't start)
    Timer { id: startWait; interval: 15000; onTriggered: { s.sel(); s.startedAt = "" } }
    Sh {
        id: statusProc
        command: [s.bin, "backup", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { return }    // no answer: what was read before stays
            if (timerQueue.busy) return      // a read before the change would move the switch back for a moment
            const unchanged = JSON.stringify(j) === JSON.stringify(s.st)
            if (s.startedAt === "" && unchanged) return
            s.sel()
            if (s.startedAt !== "" && (j.running || (j.last_try || "never") !== s.startedAt)) s.startedAt = ""
            if (!unchanged) s.st = j
        }
    }
    Sh {
        id: startProc
        script: "'" + s.bin + "' backup run --background"
        onResult: text => {
            if (exitCode !== 0) { s.sel(); s.startedAt = ""; s.message = text.trim().split("\n").pop() || "The backup didn’t start" }
            statusProc.reread()
        }
    }
    ShQueue {
        id: timerQueue
        onDone: (job, text, code) => {
            s.sel()
            if (code !== 0) s.message = text.trim().split("\n").pop()
            if (!busy) statusProc.reread()
        }
    }
    Sh {
        id: keptProc
        script: "'" + s.bin + "' backup snapshots --json --cached"
        onResult: text => {
            s.sel()
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            if (Array.isArray(j)) { s.keptError = ""; s.kept = j.sort((a, b) => parse(b.time) - parse(a.time)) }
            else s.keptError = text.trim().split("\n").pop() || "nightdrive backup gave no answer"
        }
    }
    Sh {
        id: unreadProc
        script: "'" + s.bin + "' backup unreadable --json"
        onResult: text => {
            s.sel()
            try { s.unread = JSON.parse(text) } catch (e) { s.unread = { error: text.trim().split("\n").pop() || "nightdrive backup gave no answer" } }
        }
    }
}
