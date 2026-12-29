import QtQuick
import qs
import Quickshell
import Quickshell.Io
import qs.kit

// Contacts' settings (⌘, or launcher › Settings › Apps › Contacts), one page of the kit's AppSettings: the list's order (first or last name),
// the accounts with how many contacts each has here, when the sync last ran, and the two things to do about them: sync now (S),
// and add an account (A, with Claude, as the first start does). The accounts themselves are the user's accounts.conf
// (README.md › Setting up an account); the order is lib/settings.py's, which cards.py sorts by.
AppSettings {
    id: root
    required property var app           // the window: accounts, sortBy, command, load(), startSetup(), say()
    signal closed()
    visible: false

    property string lastSync: ""        // the timer's last round: its time today, else its day and time
    property bool syncing: false

    function open() { visible = true; when.running = true }
    function close() { visible = false; closed() }
    function syncNow() {
        if (syncing) return
        syncing = true
        syncer.running = true
    }
    function addAccount() { close(); app.startSetup() }
    property string wanted: ""         // picked here and not written yet: a list read meanwhile still has the old order
    // The switch moves at once; the list follows once cards.py has read the cards again in the new order
    function sortBy(by) {
        if (by === (wanted || app.sortBy)) return
        wanted = by
        if (!sorter.running) writeOrder(by)     // else once it is through
    }
    function writeOrder(by) {
        sorter.by = by
        sorter.command = ["python3", Quickshell.shellDir + "/../lib/settings.py", "sort", by]
        sorter.running = true
    }

    onCloseAsked: close()
    keys: e => {
        if (e.key === Qt.Key_S) syncNow()
        else if (e.key === Qt.Key_A) addAccount()
        else return false
        return true
    }

    // The sync timer's last round (systemd's): "Mon 2026-10-26 14:30:12 EET"
    Process {
        id: when
        command: ["systemctl", "--user", "show", "-p", "ExecMainExitTimestamp", "--value", "nightdrive-contacts-sync.service"]
        stdout: StdioCollector {
            onStreamFinished: {
                const m = text.match(/(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})/)
                // The region's way: 14:30 today (2:30 PM in the US), else "Yesterday 14:30", "Tue 14:30", "28.10. 14:30"
                const today = Regional.iso(new Date())
                root.lastSync = !m ? "" : m[1] === today ? Regional.time(m[2]) : Regional.relative(m[1]) + " " + Regional.time(m[2])
            }
        }
    }
    Process {
        id: sorter
        property string by: ""
        stderr: StdioCollector { id: sortErr }
        onExited: code => {
            // Changed again while it was written: that one now
            if (root.wanted !== by) { Qt.callLater(() => root.writeOrder(root.wanted)); return }
            root.wanted = ""
            if (code === 0) root.app.sortBy = by
            if (code !== 0) root.app.say(sortErr.text.trim() || "Couldn't change the order.")
            root.app.loadAnew()
        }
    }
    Process {
        id: syncer
        command: [root.app.command, "sync"]
        onExited: code => {
            root.syncing = false
            root.app.say(code === 0 ? "Synced" : "Couldn't reach some accounts. Contacts tries again within 30 minutes.")
            when.running = true
        }
    }

    AppSettingsSection {
        c: root.c
        AppSettingsRow {
            c: root.c
            glyph: "arrow-down-a-z"; title: "Sort by"
            note: (root.wanted || root.app.sortBy) === "last" ? "Anna Virtanen is under V." : "Anna Virtanen is under A."
            AppSettingsChoice {
                c: root.c
                options: [{ id: "first", name: "First name" }, { id: "last", name: "Last name" }]
                value: root.wanted || root.app.sortBy
                onChosen: id => root.sortBy(id)
            }
        }
    }
    AppSettingsSection {
        c: root.c; title: "Accounts"
        // Only shown: an account is changed in accounts.conf
        Repeater {
            model: root.app.accounts
            AppSettingsRow {
                required property var modelData
                c: root.c
                glyph: "circle-user"; title: modelData.name
                note: modelData.count === 1 ? "1 contact" : modelData.count + " contacts"
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "refresh-cw"; title: "Sync"
            note: "Synced every 30 minutes. Changes you make here are sent right away." + (root.lastSync ? " Last synced: " + root.lastSync + "." : "")
            AppButton { c: root.c; glyph: "refresh-cw"; busy: root.syncing; label: root.syncing ? "Syncing…" : "Sync now"; cap: "S"; onClicked: root.syncNow() }
        }
        AppSettingsRow {
            c: root.c
            glyph: "user-plus"; title: "Add an account"
            note: "Claude sets it up with you, one step at a time."
            AppButton { c: root.c; glyph: "sparkles"; label: "Add with Claude"; cap: "A"; onClicked: root.addAccount() }
        }
    }
}
