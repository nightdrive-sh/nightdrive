import QtQuick
import Quickshell
import qs.prefs

// The launcher's Settings › Backup (docs/backup.md): the state, Back up now and the daily backup's switch, and two lists
// under it: the backups kept and the files that couldn't be read. What it reads, does and says is prefs/BackupPrefs.qml's,
// which the Settings window uses too. While not set up, its one row asks in a terminal (`nightdrive backup setup`), as the
// password has to be shown and saved there. Launcher.qml asks it like its other Levels files. Modelled on HubLevels.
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
    readonly property string summary: prefs.summary     // the Settings row's
    BackupPrefs { id: prefs; active: s.shown; onChanging: s.sel() }

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "backupnow") return prefs.busy ? "" : "Enter: back up now"
        if (cur.kind === "backuptimer") return "Enter: on/off"
        if (cur.kind === "backupsetup") return "Enter: open in a terminal"
        if (cur.kind === "backupexcludes") return "Enter: open the file"
        if (cur.kind === "stat" && cur.copy !== undefined) return level === "backupkept" ? "Enter: copy its id" : "Enter: copy"
        return ""
    }
    function opened() { prefs.read() }
    function entered(level) {
        prefs.message = prefs.dailyError = ""
        prefs.read()
        if (level === "backupkept") prefs.readKept()
        if (level === "backupunread") prefs.readUnread()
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
            prefs.openExcludes()
        } else if (it.kind === "backuptimer") {
            sel()
            prefs.setDaily(!it.switchOn)
        } else if (it.kind === "backupnow") {
            if (prefs.busy) return true
            sel()
            prefs.start()
        } else return false
        return true
    }

    function rows() {
        const st = prefs.st
        if (!prefs.seen) return [{ kind: "hint", name: "Reading the backup’s state…" }]
        if (!prefs.configured) return [
            { kind: "note", name: "Not set up: nothing on this computer is backed up" },
            { kind: "backupsetup", name: "Set up backup…", glyph: "archive", sub: prefs.setupSaid },
            { kind: "note", name: prefs.passwordSaid }
        ]
        const r = [
            { kind: "stat", name: "Last backup", glyph: prefs.alert ? "circle-alert" : prefs.problem ? "cloud-off" : st.last_ok ? "circle-check" : "clock",
              glyphColor: prefs.alert ? Theme.danger : undefined,
              summary: st.last_ok ? prefs.times.when(st.last_ok) : "none yet", subMax: 5, sub: prefs.said }
        ]
        if (st.repository) r.push({ kind: "stat", name: "Where", glyph: prefs.local ? "hard-drive" : "server",
                                    copy: st.repository, sub: st.repository,
                                    summary: st.repository_size ? prefs.size(st.repository_size) : "" })
        if (st.last_check) r.push({ kind: "stat", name: "Last check", glyph: "shield-check", summary: prefs.times.day(prefs.times.parse(st.last_check)) })
        r.push({ kind: "header", name: "Backups" })
        r.push(Object.assign({ kind: "backupnow", name: "Back up now", glyph: "refresh-cw", summary: prefs.progress },
                             prefs.busy ? { sub: prefs.doing } : prefs.message !== "" ? { sub: prefs.message } : {}))
        r.push({ kind: "backuptimer", name: "Daily backup", glyph: "calendar-sync", switchOn: prefs.daily, switchBusy: prefs.turning, sub: prefs.dailySaid })
        r.push({ kind: "nav", name: "Kept backups", glyph: "history", target: "backupkept",
                 summary: typeof st.snapshots === "number" ? st.snapshots + "" : undefined })
        r.push({ kind: "backupexcludes", name: "What is left out…", glyph: "folder-minus", sub: prefs.excludesSaid })
        if (prefs.sum.unreadable) r.push({ kind: "nav", name: "Files that couldn’t be read", glyph: "file-x", target: "backupunread", summary: prefs.sum.unreadable + "" })
        r.push({ kind: "note", name: "Getting files back: nightdrive backup restore (docs: Backup)" })
        return r
    }

    function keptRows() {
        if (prefs.keptError !== "") return [{ kind: "hint", name: "The list didn’t come" }, { kind: "note", name: prefs.keptError }]
        if (prefs.kept === null) return [{ kind: "hint", name: "Asking for the list…" }]
        if (!prefs.own.length) return [{ kind: "hint", name: "No backups of this computer yet" }]
        const r = prefs.own.map(x => ({ kind: "stat", name: x.name, glyph: "archive", copy: x.id, summary: x.id, sub: x.said }))
        if (prefs.others) r.push({ kind: "note", name: "And " + prefs.count(prefs.others, "backup") + " of other computers in the same place" })
        r.push({ kind: "note", name: "One back as files: nightdrive backup restore ID FOLDER" })
        return r
    }

    function unreadRows() {
        const unread = prefs.unread
        if (unread === null) return [{ kind: "hint", name: "Reading the list…" }]
        if (unread.error) return [{ kind: "hint", name: "The list didn’t come" }, { kind: "note", name: unread.error }]
        if (!unread.count) return [{ kind: "hint", name: "The last backup read every file" }]
        if (!prefs.unreadFiles.length) return [{ kind: "hint", name: prefs.count(unread.count, "file") + " couldn’t be read, names not saved" },
                                               { kind: "note", name: "The last backup only counted them. The next backup lists them here" }]
        const r = prefs.unreadFiles.map(f => ({ kind: "stat", name: f.name, glyph: "file-x", copy: f.path, sub: f.said }))
        if (prefs.unreadMore) r.push({ kind: "note", name: "And " + prefs.unreadMore + " more" })
        r.push({ kind: "note", name: "Not in the backup: another user’s, or gone while it ran" })
        return r
    }
}
