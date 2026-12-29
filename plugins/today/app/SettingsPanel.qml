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

    // As changed here. What the store has is taken only while nothing changed here is still to be written and read back
    property bool invite: true
    property bool suggest: true
    property int few: 3
    property bool changed: false
    property var queue: []                      // commands, one at a time: two side by side could end in the wrong order
    property string failed: ""                  // the row whose change couldn't be saved: invite, suggest, few
    readonly property bool ready: !!(store.data && store.data.settings)

    function load() {
        if (!ready || changed) return
        const s = store.data.settings
        invite = s.invite !== false; suggest = s.suggest !== false; few = s.few
    }
    Component.onCompleted: load()
    onVisibleChanged: if (visible) { failed = ""; load() } else finish()
    Connections { target: root.store; function onDataChanged() { if (!root.queue.length && !root.store.again) root.changed = false; root.load() } }

    function change(row, command) {
        failed = ""
        changed = true
        queue = queue.concat([{ row: row, command: command }])
        next()
    }
    function next() {
        if (writer.running) return
        if (!queue.length) { if (!visible) finish(); return }
        writer.command = queue[0].command
        writer.running = true
    }
    // A failed change shows as it was once the settings are read back
    function finish() { if (changed && !queue.length) store.reread() }
    Process {
        id: writer
        onExited: code => {
            const was = root.queue[0]
            root.queue = root.queue.slice(1)
            if (code !== 0) { root.failed = was.row; root.finish() }
            else if (root.store.loading) root.store.reread()        // that reading may have begun before this was written
            Qt.callLater(root.next)
        }
    }
    function note(row, text) { return failed === row ? "Couldn’t save this. Try again." : text }

    AppSettingsSection {
        c: root.c
        AppSettingsRow {
            c: root.c
            glyph: "bell"; title: "Morning notification"
            tone: root.failed === "invite" ? "bad" : ""
            note: root.note("invite", "Shown when you first unlock the computer each day.")
            AppSettingsSwitch {
                c: root.c; enabled: root.ready; on: root.invite
                onToggled: {
                    root.invite = !root.invite
                    root.change("invite", [Quickshell.env("HOME") + "/.local/bin/nightdrive", "rules", root.invite ? "unmute" : "mute", "default:today.morning"])
                }
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "sparkles"; title: "Suggestions from Claude"
            tone: root.failed === "suggest" ? "bad" : ""
            note: root.note("suggest", "On quiet days, Claude suggests which open tasks to do. Claude sees only the tasks and events you allow in Settings › Claude › Access. It never sees your mail here.")
            AppSettingsSwitch {
                c: root.c; enabled: root.ready; on: root.suggest
                onToggled: { root.suggest = !root.suggest; root.change("suggest", [root.store.today, "set", "suggest", root.suggest ? "on" : "off"]) }
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "coffee"; title: "Quiet day"
            tone: root.failed === "few" ? "bad" : ""
            note: root.note("few", "When a day counts as quiet.")
            AppSettingsChoice {
                c: root.c; enabled: root.ready; menuWidth: 220
                // 0 to 20: lib/settings.py's FEW_MAX
                options: Array.from({ length: 21 }, (_, n) => ({ id: String(n), name: n === 0 ? "Never" : n === 1 ? "No tasks due" : "Fewer than " + n + " tasks due" }))
                value: String(root.few)
                onChosen: id => { root.few = +id; root.change("few", [root.store.today, "set", "few", id]) }
            }
        }
    }
    AppSettingsText { c: root.c; text: "Suggestions come once a day. Press R in Today for new ones." }
}
