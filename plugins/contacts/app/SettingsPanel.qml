import QtQuick
import qs
import Quickshell
import Quickshell.Io
import qs.kit

// Contacts' settings (⌘, or launcher › Settings › Apps › Contacts): the list's order (first or last name, F and L), the
// accounts with how many contacts each has here, when the sync last ran, and the two things to do about them: sync now,
// and add an account (with Claude, as the first start does). The accounts themselves are the user's accounts.conf
// (README.md › Setting up an account); the order is lib/settings.py's, which cards.py sorts by.
AppPanel {
    id: root
    required property var app           // the window: accounts, sortBy, command, load(), startSetup(), say()
    signal closed()
    visible: false
    cardWidth: 520
    spacing: 22

    property string lastSync: ""        // the timer's last round: its time today, else its day and time
    property bool syncing: false

    function open() { visible = true; forceActiveFocus(); when.running = true }
    function close() { visible = false; closed() }
    function syncNow() {
        if (syncing) return
        syncing = true
        syncer.running = true
    }
    function addAccount() { close(); app.startSetup() }
    // The switch moves at once; the list follows once cards.py has read the cards again in the new order
    function sortBy(by) {
        if (by === app.sortBy || sorter.running) return
        app.sortBy = by
        sorter.command = ["python3", Quickshell.shellDir + "/../lib/settings.py", "sort", by]
        sorter.running = true
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape || ((k === Qt.Key_Comma) && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)))) close()
        else if (k === Qt.Key_S) syncNow()
        else if (k === Qt.Key_A) addAccount()
        else if (k === Qt.Key_F) sortBy("first")
        else if (k === Qt.Key_L) sortBy("last")
        e.accepted = true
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
        stderr: StdioCollector { id: sortErr }
        onExited: code => {
            if (code !== 0) root.app.say(sortErr.text.trim() || "Couldn't change the order.")
            root.app.load()     // also after a failure: the switch goes back to what the file says
        }
    }
    Process {
        id: syncer
        command: [root.app.command, "sync"]
        onExited: code => {
            root.syncing = false
            root.app.say(code === 0 ? "Synced" : "Some accounts couldn't be reached: they sync at the next round.")
            when.running = true
        }
    }

    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; width: parent.width - escHint.width; text: "Settings"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "esc" }
    }

    Item {
        width: parent.width
        implicitHeight: order.implicitHeight
        Text { anchors.verticalCenter: parent.verticalCenter; text: "Sort by"; color: c.text; font.family: c.font; font.pixelSize: Theme.size.body }
        AppSegments {
            id: order
            anchors.right: parent.right
            c: root.c
            tipAlign: "right"
            options: [{ label: "First name", tip: "Anna Virtanen under A", keys: "F" },
                      { label: "Last name", tip: "Anna Virtanen under V", keys: "L" }]
            current: root.app.sortBy === "last" ? 1 : 0
            onPicked: i => root.sortBy(i === 1 ? "last" : "first")
        }
    }

    Column {
        width: parent.width
        spacing: 10
        Text { text: "Accounts"; color: c.text; font.family: c.font; font.pixelSize: Theme.size.body }
        Repeater {
            model: root.app.accounts
            delegate: Row {
                required property var modelData
                width: parent.width
                Text { textFormat: Text.PlainText; width: parent.width - count.width; elide: Text.ElideRight; text: modelData.name; color: c.title; font.family: c.font; font.pixelSize: Theme.size.small }
                Text { id: count; text: modelData.count + " contacts"; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small }
            }
        }
        Text {
            textFormat: Text.PlainText
            width: parent.width; wrapMode: Text.Wrap; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
            text: root.syncing ? "Syncing…"
                : "Synced both ways every 30 minutes" + (root.lastSync ? ", last at " + root.lastSync : "") + ". A change made here goes at once."
        }
    }

    // The kit's large pill answers with their keys as caps (as Files' Print panel, #4927); Sync now turns while it runs.
    // A Flow: a narrow window's card puts the second under the first
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "refresh-cw"; busy: root.syncing; label: "Sync now"; cap: "S"; onClicked: root.syncNow() }
        AppButton { c: root.c; large: true; panelAnswer: true; glyph: "sparkles"; label: "Add an account with Claude"; cap: "A"; onClicked: root.addAccount() }
    }

    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "Your contacts are in the Launcher's search too (Launcher › Settings › Launcher), and Mail completes addresses from them."
    }
}
