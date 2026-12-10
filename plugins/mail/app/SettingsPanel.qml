import QtQuick
import qs
import qs.kit

// Settings (⌘,): one row per choice on the kit's row ground, its choices the kit's segments (#4968); ↑/↓ a row, ←/→ or
// a click changes it, Esc, Close or ⌘, closes. Under them the account's signature (SignatureSettings.qml, ⏎ edits it)
// and sorting rules (RulesSettings.qml), which ↓ goes on into and ⌫ ends. Apart from shell.qml, which keeps the
// settings themselves (settings.json) and shows this panel over the window.
AppPanel {
    id: settingsPanel
    required property var win
    readonly property var settingRows: [
        { key: "composeFloats", title: "New windows", choices: [[true, "Floating"], [false, "In the grid"]],
          hint: "Where writing and message windows open" },
        { key: "view", title: "Messages open as", choices: [[0, "Text"], [1, "HTML, dark"], [2, "HTML as sent"]],
          hint: "How a message shows first, when it has HTML (h changes it)" },
        { key: "claudeReads", title: "Claude reads", choices: [["thread", "The whole thread"], ["selection", "Only what I select"]],
          hint: "What is sent to Claude when it writes a reply (⌘⇧C)" }
    ]
    visible: win.showSettings
    c: win.look
    spacing: 20
    property int row: 0
    onOutsideTapped: win.showSettings = false
    readonly property int settingCount: settingRows.length
    readonly property int signatureRow: settingCount        // then the rules, one row each
    Keys.onPressed: e => {
        if (signature.editing) return       // what the field leaves unused (↑ on its first line) isn't the panel's
        const last = signatureRow + rulesList.rules.length
        const r = settingsPanel.settingRows[row]
        const i = r ? r.choices.findIndex(ch => ch[0] === win.settings[r.key]) : -1
        if (e.key === Qt.Key_Escape) win.showSettings = false
        else if (e.key === Qt.Key_Down) row = Math.min(row + 1, last)
        else if (e.key === Qt.Key_Up) row = Math.max(row - 1, 0)
        else if (r && e.key === Qt.Key_Left && i > 0) win.setting(r.key, r.choices[i - 1][0])
        else if (r && e.key === Qt.Key_Right && i < r.choices.length - 1) win.setting(r.key, r.choices[i + 1][0])
        else if (row === signatureRow && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) signature.edit()
        else if (!r && row > signatureRow && (e.key === Qt.Key_Backspace || e.key === Qt.Key_Delete)) {
            rulesList.removeAt(row - signatureRow - 1)
            row = Math.max(0, Math.min(row, last - 1))
        }
        else return
        e.accepted = true
    }
    Text { width: parent.width; text: "Settings"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    // Each setting on the kit's row ground, lit where the keys are (#4968, as Calendar's): its title, the kit's
    // segments and its hint. z: a segment's tip hangs over the rows after it
    Column {
        z: 2
        width: parent.width
        spacing: 6
        Repeater {
            model: settingsPanel.settingRows
            delegate: Rectangle {
                id: settingRow
                required property var modelData
                required property int index
                readonly property bool here: settingsPanel.row === index
                z: settingsPanel.settingCount - index
                width: parent.width
                height: body.implicitHeight + 20
                radius: c.radius
                color: c.rowFill(false, here, false, false)
                border.color: c.rowLine(false, here, false, true)
                border.width: c.rowFramed(here, true) ? 2 : 1
                TapHandler { onTapped: settingsPanel.row = settingRow.index }
                Column {
                    id: body
                    x: 12; y: 10; width: parent.width - 24
                    spacing: 8
                    Text { text: settingRow.modelData.title; color: settingRow.here ? c.title : c.text; font.family: c.font; font.pixelSize: Theme.size.body }
                    AppSegments {
                        c: settingsPanel.c
                        options: settingRow.modelData.choices.map(ch => ({ label: ch[1] }))
                        current: Math.max(0, settingRow.modelData.choices.findIndex(ch => ch[0] === win.settings[settingRow.modelData.key]))
                        onPicked: i => { settingsPanel.row = settingRow.index; win.setting(settingRow.modelData.key, settingRow.modelData.choices[i][0]) }
                    }
                    Text { width: parent.width; wrapMode: Text.Wrap; text: settingRow.modelData.hint; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption }
                }
            }
        }
    }
    SignatureSettings {
        id: signature
        width: parent.width
        win: settingsPanel.win
        current: settingsPanel.row === settingsPanel.signatureRow
        onEditingChanged: if (editing) settingsPanel.row = settingsPanel.signatureRow
        onFinished: settingsPanel.forceActiveFocus()
    }
    RulesSettings {
        id: rulesList
        width: parent.width
        win: settingsPanel.win
        current: settingsPanel.row - settingsPanel.signatureRow - 1
    }
    // Close as the kit's answers are, its Esc a cap, rather than an esc cap alone in the header
    AppButton {
        c: settingsPanel.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: win.showSettings = false
    }
}
