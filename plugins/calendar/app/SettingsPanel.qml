import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Settings (⌘,, `calendar settings`), one page of the kit's AppSettings, which does the keys: the events' reminders, the reminder a timed
// event without one of its own gets, and the notification with Join a minute before a meeting (#3444); then the Google accounts
// (GoogleAccounts, #4081), where ⌫ removes the row's. The settings are the command's (`calendar reminders`, lib/settings.py), which the
// reminders' timer reads too: read from it on open and after each change, so the panel shows what the timer will do.
AppSettings {
    id: root
    required property var app
    required property QtObject signIn       // GoogleSignIn: the accounts' sign-in
    property var settings: ({ reminders: true, default_reminder: null, join_notice: true })
    signal closed()
    signal addGoogle(var names)             // the Add panel, told the names already taken
    signal removeGoogle(var account)
    visible: false
    onCloseAsked: close()
    keys: e => (e.key === Qt.Key_Backspace || e.key === Qt.Key_Delete) && google.removeAt(stop)

    function open() { load(); visible = true }
    function close() { visible = false; closed() }
    function load() { reader.running = true; google.load() }
    // A choice shows at once, so a second ← → goes on from it; those made while one is still being written wait for it, the latest of each
    // setting
    property var pending: ({})
    readonly property bool waiting: Object.keys(pending).length > 0
    function set(key, value) {
        const shown = Object.assign({}, settings); shown[key] = value; settings = shown
        if (writer.running) { pending = Object.assign({}, pending, { [key]: value }); return }
        writer.command = [app.command, "reminders", "--json"].concat(
            key === "reminders" ? [value ? "on" : "off"] : key === "join_notice" ? ["join", value ? "on" : "off"]
                : ["default", value === null ? "none" : String(value)])
        writer.running = true
    }

    Process {
        id: reader
        command: [root.app.command, "reminders", "--json"]
        // A write's own refresh (ipc refresh → load()) would put back the value before a choice still being written
        stdout: StdioCollector { onStreamFinished: { if (root.waiting || writer.running) return; try { root.settings = JSON.parse(text).settings } catch (e) {} } }
    }
    Process {
        id: writer
        // With a choice waiting, the written one would only flash back before it
        stdout: StdioCollector { onStreamFinished: { if (root.waiting) return; try { root.settings = JSON.parse(text).settings } catch (e) {} } }
        stderr: StdioCollector { onStreamFinished: if (text.trim()) root.app.say(text.trim().split("\n").pop(), false, true) }
        // A failed write (no choice waiting) shows what is saved again, not the choice shown before it
        onExited: code => {
            if (root.waiting) {
                const left = Object.assign({}, root.pending), key = Object.keys(left)[0], value = left[key]
                delete left[key]
                root.pending = left
                root.set(key, value)
            }
            else if (code !== 0) reader.running = true
        }
    }

    AppSettingsSection {
        c: root.c
        title: "Reminders"
        AppSettingsRow {
            c: root.c
            glyph: "bell"; title: "Event reminders"
            note: "Show a notification before events, even when Calendar is closed."
            AppSettingsSwitch { c: root.c; on: root.settings.reminders; onToggled: root.set("reminders", !root.settings.reminders) }
        }
        // These two mean nothing while the reminders are off: dimmed, still changeable
        AppSettingsRow {
            c: root.c
            opacity: root.settings.reminders ? 1 : 0.5
            glyph: "bell-plus"; title: "Default reminder"
            note: "For events that have no reminder of their own. Not for all-day events."
            AppSettingsChoice {
                c: root.c
                menuWidth: 150
                options: [{ id: "null", name: "None" }, { id: "0", name: "At the start" }, { id: "5", name: "5 min" }, { id: "10", name: "10 min" },
                          { id: "15", name: "15 min" }, { id: "30", name: "30 min" }, { id: "60", name: "1 hour" }]
                value: String(root.settings.default_reminder)
                onChosen: id => root.set("default_reminder", JSON.parse(id))
            }
        }
        AppSettingsRow {
            c: root.c
            opacity: root.settings.reminders ? 1 : 0.5
            glyph: "video"; title: "Meeting starting"
            note: "Show a Join button one minute before a Teams, Meet, Zoom or Webex meeting."
            AppSettingsSwitch { c: root.c; on: root.settings.join_notice; onToggled: root.set("join_notice", !root.settings.join_notice) }
        }
    }
    GoogleAccounts {
        id: google
        c: root.c
        app: root.app
        signIn: root.signIn
        onChanged: Qt.callLater(root.settle)
        onAddAsked: root.addGoogle(accounts.map(a => a.name))
        onRemoveAsked: a => root.removeGoogle(a)
    }
}
