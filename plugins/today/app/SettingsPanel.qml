import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Today's settings (⌘, and `today settings`), one page of the kit's AppSettings: the morning notification (its default rule, muted or not:
// `nightdrive rules mute default:today.morning`, as Settings › Notifications would), Claude's suggestions on a quiet day, and how few tasks
// make a day quiet (today set …, lib/settings.py). Each is saved as it is changed. The review is read again once the panel closes: on the
// way through the choices a day may count as quiet for a moment, and reading it then would ask Claude for suggestions nobody wanted.
AppSettings {
    id: root
    required property QtObject store
    signal done()
    onCloseAsked: done()

    signal said(string text)                    // what the panel can't show any more: a change that failed after it closed

    // As changed here. What the store has is taken only while nothing changed here is still to be written and read back
    property bool invite: true
    property bool suggest: true
    property int few: 3
    property bool changed: false
    property var queue: []                      // { row, command, was }, one at a time: two side by side could end in the wrong order
    property var failed: ({})                   // the rows whose change couldn't be saved: invite, suggest, few
    readonly property bool ready: !!(store.data && store.data.settings)

    function load() {
        if (!ready || changed) return
        const s = store.data.settings
        invite = s.invite !== false; suggest = s.suggest !== false; few = s.few
    }
    Component.onCompleted: load()
    onVisibleChanged: {
        store.held = visible                    // no suggestions asked for meanwhile
        if (visible) { failed = ({}); load() } else finish()
    }
    Connections { target: root.store; function onDataChanged() { if (!root.queue.length && !root.store.again) root.changed = false; root.load() } }

    function fail(row, on) { failed = Object.assign({}, failed, { [row]: on }) }
    function change(row, value, command) {
        fail(row, false)
        changed = true
        // One of the same row that hasn't begun gives way to this
        const same = queue.findIndex((q, i) => q.row === row && (i > 0 || !writer.running))
        const next_ = { row: row, command: command, was: same < 0 ? root[row] : queue[same].was }
        root[row] = value
        queue = same < 0 ? queue.concat([next_]) : queue.map((q, i) => i === same ? next_ : q)
        next()
    }
    function next() {
        if (writer.running) return
        if (!queue.length) { if (!visible) finish(); return }
        writer.command = queue[0].command
        writer.running = true
    }
    function finish() { if ((changed || store.missed) && !queue.length) store.reread() }
    Process {
        id: writer
        onExited: code => {
            const done = root.queue[0], rest = root.queue.slice(1)
            if (code !== 0) {
                // As it was, unless it was changed again: that one is still to be written, and falls back to the same
                const later = rest.find(q => q.row === done.row)
                if (later) later.was = done.was
                else {
                    root[done.row] = done.was
                    root.fail(done.row, true)
                    if (!root.visible) root.said("Couldn’t save Today’s settings. Try again.")
                }
            }
            root.queue = rest
            if (root.store.loading) root.store.reread()             // that reading may have begun before this was written
            Qt.callLater(root.next)
        }
    }
    // The window closes with changes still to be written: they go on without it, in their order. The one under way may end with the window,
    // so it is among them
    Component.onDestruction: {
        if (!queue.length) return
        const all = queue.map(q => q.command.map(a => "'" + a.replace(/'/g, "'\\''") + "'").join(" "))
        Quickshell.execDetached(["sh", "-c", all.join("; ")])
    }
    function note(row, text) { return failed[row] ? "Couldn’t save this. Try again." : text }

    AppSettingsSection {
        c: root.c
        AppSettingsRow {
            c: root.c
            glyph: "bell"; title: "Morning notification"
            tone: root.failed.invite ? "bad" : ""
            note: root.note("invite", "Shown when you first unlock the computer each day.")
            AppSettingsSwitch {
                c: root.c; enabled: root.ready; on: root.invite
                onToggled: root.change("invite", !root.invite, [Quickshell.env("HOME") + "/.local/bin/nightdrive", "rules", root.invite ? "mute" : "unmute", "default:today.morning"])
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "sparkles"; title: "Suggestions from Claude"
            tone: root.failed.suggest ? "bad" : ""
            note: root.note("suggest", "On quiet days, Claude suggests which open tasks to do. Claude sees only the tasks and events you allow in Settings › Claude › Access. It never sees your mail here.")
            AppSettingsSwitch {
                c: root.c; enabled: root.ready; on: root.suggest
                onToggled: root.change("suggest", !root.suggest, [root.store.today, "set", "suggest", root.suggest ? "off" : "on"])
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "coffee"; title: "Quiet day"
            tone: root.failed.few ? "bad" : ""
            note: root.note("few", "When a day counts as quiet.")
            AppSettingsChoice {
                c: root.c; enabled: root.ready; menuWidth: 220
                // 0 to 20: lib/settings.py's FEW_MAX
                options: Array.from({ length: 21 }, (_, n) => ({ id: String(n), name: n === 0 ? "Never" : n === 1 ? "No tasks due" : "Fewer than " + n + " tasks due" }))
                value: String(root.few)
                onChosen: id => root.change("few", +id, [root.store.today, "set", "few", id])
            }
        }
    }
    AppSettingsText { c: root.c; text: "Suggestions come once a day. Press R in Today for new ones." }
}
