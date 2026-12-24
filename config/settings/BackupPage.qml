import Quickshell
import qs.prefs

// Backup & Hub: this computer's backup, Nightdrive Hub, the settings' own sync and Companion (the launcher's BackupLevels,
// HubLevels and CompanionLevels). Nothing here waits for the network: each says what this computer knows of itself. What
// asks questions (setting up, joining, a conflict's choice) runs in a terminal, and the rows change once it has ended
SettingsPage {
    id: page
    // Read again and again: all on the page itself, inside a row's own page only what that shows
    function shows(...rows) { return active && (inside === "" || rows.includes(inside)) }
    function read() { backup.read(); hub.read(); sync.read(); companion.read(); readList() }
    function readList() {
        if (inside === "kept-backups") backup.readKept()
        if (inside === "backup-unread") backup.readUnread()
    }
    onInsideChanged: if (active) readList()
    BackupPrefs { id: backup; active: page.shows("kept-backups", "backup-unread") }
    HubPrefs { id: hub; active: page.shows("hub", "sync-settings") }
    SyncPrefs { id: sync; active: page.shows("sync-settings") }
    CompanionPrefs { id: companion; active: page.shows("companion") }

    // The words are written for the middle of a line in the launcher: here they stand alone
    function cap(text) { return text.charAt(0).toUpperCase() + text.slice(1) }
    function says(id, name, note, glyph) { return { id: id, kind: "info", name: name, note: note || undefined, glyph: glyph || "info", wraps: true } }
    function command(id, name, glyph, note, ...args) {
        return { id: id, kind: "terminal", name: name, glyph: glyph, note: note || undefined, wraps: true, run: [backup.bin].concat(args) }
    }

    readonly property var st: backup.st
    // Not set up, the page has only the way to it. From the status itself: of two properties one changes first, and for that
    // moment the rows would be gone
    readonly property bool none: st.configured === false
    readonly property var backUp: none
        ? command("", "Set up backup…", "archive", backup.setupSaid + ". " + backup.passwordSaid, "backup", "setup")
        : { kind: "action", wraps: true, off: !backup.configured || backup.busy, run: () => backup.start(),
            text: cap(backup.busy ? backup.progress : backup.summary), danger: backup.alert && !backup.busy,
            glyph: backup.alert && !backup.busy ? "circle-alert" : undefined,
            note: !backup.seen ? undefined : backup.busy ? backup.doing : backup.message || backup.said
                + (backup.problem && st.last_ok ? ". Last backup: " + backup.times.when(st.last_ok) : "") }
    readonly property var keptRows: backup.keptError !== "" ? [says("error", "The list didn’t come", backup.keptError, "circle-alert")]
        : backup.kept === null ? [says("reading", "Asking for the list…", "", "history")]
        : (backup.own.length ? backup.own.map(x => ({ id: "kept:" + x.id, kind: "copy", name: cap(x.name), title: "The backup’s id", glyph: "archive",
                copy: x.id, text: x.id, note: x.said })) : [says("none", "No backups of this computer yet", "", "archive")])
            .concat(backup.others ? [says("others", "And " + backup.count(backup.others, "backup") + " of other computers", "In the same place")] : [],
                    backup.own.length ? [says("restore", "Getting files back", "In a terminal: nightdrive backup restore ID FOLDER", "archive-restore")] : [])
    readonly property var unreadRows: backup.unread === null ? [says("reading", "Reading the list…", "", "file-x")]
        : backup.unread.error ? [says("error", "The list didn’t come", backup.unread.error, "circle-alert")]
        : !backup.unread.count ? [says("none", "The last backup read every file", "", "circle-check")]
        : !backup.unreadFiles.length ? [says("unnamed", backup.count(backup.unread.count, "file") + " couldn’t be read",
                "The last backup only counted them. The next backup lists them here", "file-x")]
        : [says("why", "Not in the backup", "Another user’s, or gone while it ran")]
            .concat(backup.unreadFiles.map(f => ({ id: "file:" + f.path, kind: "copy", name: f.name, title: "The file’s path", glyph: "file-x", copy: f.path, note: f.said })),
                    backup.unreadMore ? [says("more", "And " + backup.unreadMore + " more")] : [])

    readonly property var joinRows: [
        command("setup", "Set up a Hub…", "server-cog", hub.onceSaid, "hub", "setup"),
        command("join", "Join a Hub…", "log-in", "One you have set up already", "hub", "join")]
    readonly property var hubRows: !hub.seen ? [says("reading", "Reading the Hub’s state…", "", "server")] : !hub.joined ? joinRows : [
            { id: "sync", kind: "action", name: "Sync now", glyph: hub.trouble !== "" ? hub.glyph : "refresh-cw", off: hub.syncing, danger: hub.failed && !hub.syncing,
              text: hub.syncing ? "Syncing…" : cap(hub.lastSync), note: hub.message || hub.trouble || undefined, wraps: true, run: () => hub.sync() }]
        // join asks there, after saying whose machine it is: the person decides then, not by one ⏎ here
        .concat(hub.changed ? [command("new", "Use the new Hub…", "log-in", "", "hub", "join", hub.st.url || "")] : [], [
            { id: "address", kind: "copy", name: "Address", glyph: "server", copy: hub.st.url || "", text: hub.st.url || "" }],
            hub.offsite ? [{ id: "offsite", kind: "info", name: "The Hub’s backup", glyph: hub.offsite.wrong ? "circle-alert" : "archive", text: cap(hub.offsite.text),
                note: hub.offsite.said || undefined, wraps: true, danger: hub.offsite.wrong }] : [],
            hub.apps.map(a => Object.assign(says("app:" + a.id, a.name, cap(a.said), a.glyph), { section: "Apps" })),
            [Object.assign(says("live", hub.live ? "Syncs on every change, here or on the Hub" : "Syncs every few minutes",
                (hub.live ? "" : "On every change: nightdrive hub timer on. ") + "To leave the Hub: nightdrive hub leave"), { section: "More" })])

    readonly property var syncRows: !sync.seen ? [says("reading", "Reading the sync’s state…", "", "refresh-cw")]
        : !sync.joined ? [command("join", "Sync settings…", "folder-sync", sync.joinSaid, "sync", "join")]
        : sync.conflict ? [command("conflict", "Choose between two values…", "git-merge", sync.conflictSaid, "sync")]
        : [{ id: "sync", kind: "action", name: "Sync now", glyph: "refresh-cw", off: sync.syncing, text: sync.syncing ? "Syncing…" : cap(sync.lastSync),
             note: sync.said || sync.joinSaid, wraps: true, danger: sync.failed && !sync.syncing, run: () => sync.sync() }]
            .concat(sync.missing.length ? [command("programs", "Install programs from your other computers…", "package-plus", sync.missing.join(", "), "sync", "programs", "install")] : [],
                    sync.gone.length ? [says("gone", "Removed on another computer, still here", sync.gone.join(", ") + " (Launcher › System › Remove)", "package-minus")] : [])

    readonly property var companionRows: [{ id: "on", name: "Companion", glyph: "tablet-smartphone", on: companion.on, set: on => companion.set(on), off: companion.state === "",
            note: companion.message || companion.what, wraps: true }]
        .concat(companion.state !== "" && !companion.tailscale ? [says("tailscale", "Needs Tailscale, logged in", "Network › Tailscale", "triangle-alert")] : [],
            companion.on && companion.url ? [{ id: "address", kind: "copy", name: "Address", glyph: "link", copy: companion.url, text: companion.url,
                note: companion.running ? companion.openSaid : "Starting…", wraps: true }] : [])

    controls: ({
        "back-up": backUp,
        "daily-backup": { kind: "switch", on: backup.daily, set: on => backup.setDaily(on), off: !backup.configured || backup.turning, away: none, wraps: true,
            note: backup.configured ? backup.dailySaid : undefined },
        "kept-backups": { kind: "page", text: typeof st.snapshots === "number" ? st.snapshots + "" : "", off: !backup.configured, away: none, rows: keptRows },
        "backup-unread": { kind: "page", text: !backup.configured ? "" : backup.sum.unreadable ? backup.sum.unreadable + "" : "None", off: !backup.configured, away: none, rows: unreadRows },
        "backup-excludes": { kind: "action", opens: true, off: !backup.configured, away: none, note: backup.excludesSaid, run: () => backup.openExcludes() },
        "backup-place": { kind: "copy", glyph: backup.local ? "hard-drive" : "server", copy: st.repository || "", text: st.repository || "", away: none,
            note: [st.repository_size ? backup.size(st.repository_size) : "", st.last_check ? "Checked " + backup.times.day(backup.times.parse(st.last_check)) : ""].filter(x => x).join(" · ") || undefined },

        "hub": { kind: "page", text: !hub.seen ? "" : hub.joined ? cap(hub.summary) : "Not joined", danger: hub.failed, rows: hubRows,
            note: hub.seen && !hub.joined ? "Tasks stays on this computer only" : undefined },
        "sync-settings": { kind: "page", off: !hub.joined, rows: syncRows, danger: hub.joined && (sync.conflict || sync.failed),
            text: !hub.seen || !sync.seen ? "" : !hub.joined ? "Needs a Hub" : !sync.joined ? "Off" : sync.syncing ? "Syncing…" : sync.conflict ? "Waits for your choice"
                : sync.failed ? "Failed" : cap(sync.lastSync) },
        "companion": { kind: "page", text: companion.state === "" ? "" : companion.on ? "On" : "Off", rows: companionRows }
    })
}
