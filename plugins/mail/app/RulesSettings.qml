import QtQuick
import qs
import qs.kit

// Settings' Sorting: the account's sorting rules (#3733), each sender (or domain) and the folder its mail goes to. Remove (⏎, or ⌫) ends
// one, and ⌘Z brings it back. The rules come from dragging mail into your own folders, so there is nothing to add here
AppSettingsSection {
    id: root
    required property var win
    readonly property var rules: win.sorter.rules.filter(r => r.account === win.account.id)
        .slice().sort((a, b) => (a.folder + (a.sender || a.domain)).localeCompare(b.folder + (b.sender || b.domain)))
    title: "Sorting rules"

    // ⌫ on a rule's row (stop: the row AppSettings' keys are on)
    function key(e, stop) {
        if (e.key !== Qt.Key_Backspace && e.key !== Qt.Key_Delete || !stop || !stop.rule) return false
        stop.act()
        return true
    }

    AppSettingsText {
        c: root.c
        bottomPadding: 6
        text: !root.rules.length ? "No rules yet. Drag a message to one of your folders to make one."
            : "New mail " + (root.win.accounts.length > 1 ? "to " + root.win.account.address + " " : "")
              + "from these senders goes straight to a folder. You get no notification."
    }
    Repeater {
        model: root.rules
        AppSettingsRow {
            id: row
            required property var modelData
            readonly property var rule: modelData
            c: root.c
            glyph: "folder"
            title: rule.sender || "Everyone at " + rule.domain
            note: "To " + rule.folder
            AppButton {
                c: root.c
                label: "Remove"; cap: row.here ? "⌫" : ""
                onClicked: root.win.operations.stopSorting(row.rule)
            }
        }
    }
}
