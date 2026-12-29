import QtQuick
import Quickshell
import qs
import qs.kit

// Settings' Sorting: the account's sorting rules (#3733), each sender (or domain) and the folder its mail goes to. Remove (⏎, or ⌫) ends
// one, and ⌘Z brings it back. The rules come from dragging mail into your own folders, so there is nothing to add here
AppSettingsSection {
    id: root
    required property var win
    required property AppSettings frame     // the panel: the row its keys are on
    readonly property var rules: win.sorter.rules.filter(r => r.account === win.account.id)
        .slice().sort((a, b) => (a.folder + (a.sender || a.domain)).localeCompare(b.folder + (b.sender || b.domain)))
    title: "Sorting rules"

    // ⌫ on a rule's row, not from the sidebar beside it
    function key(e) {
        const row = frame.stop
        if (e.key !== Qt.Key_Backspace && e.key !== Qt.Key_Delete || !row || !row.rule || !row.here) return false
        row.act()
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
        // As texts, by which ScriptModel keeps the rows of the rules that stay: made anew with each reading of rules.json, they had no place
        // yet as the keys looked for theirs, which went to the last rule, for the next ⌫ to end
        model: ScriptModel { values: root.rules.map(r => JSON.stringify(r)) }
        onItemRemoved: Qt.callLater(root.frame.settle)
        AppSettingsRow {
            id: row
            required property string modelData
            readonly property var rule: JSON.parse(modelData)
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
