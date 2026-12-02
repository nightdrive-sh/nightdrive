import QtQuick
import qs
import qs.kit

// Settings (⌘,): one row per choice; ←/→ or a click changes it, Esc or ⌘, closes. Under them the account's signature
// (SignatureSettings.qml, ⏎ edits it) and sorting rules (RulesSettings.qml), which ↓ goes on into and ⌫ ends. Apart from shell.qml, which keeps the settings themselves
// (settings.json) and shows this panel over the window.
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
    spacing: 28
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
    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; text: "Settings"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium; width: parent.width - escHint.width }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: win.look; keys: "esc" }
    }
    Repeater {
        model: settingsPanel.settingRows
        delegate: Column {
            id: settingRow
            required property var modelData
            required property int index
            width: parent.width
            spacing: 10
            Text { text: modelData.title; color: index === settingsPanel.row ? c.title : c.text; font.family: c.font; font.pixelSize: Theme.size.body }
            // A Flow and a wrapping hint, so a narrow card (#2030) takes them on more lines rather than past its edge
            Flow {
                width: parent.width
                spacing: 8
                Repeater {
                    model: settingRow.modelData.choices
                    delegate: Rectangle {
                        id: choice
                        required property var modelData
                        readonly property bool on: win.settings[settingRow.modelData.key] === modelData[0]
                        implicitWidth: choiceText.implicitWidth + 32
                        implicitHeight: 34
                        radius: height / 2     // a pill, as the apps' buttons (#4102)
                        color: on ? c.sel : chh.hovered ? c.hover : "transparent"
                        border.color: on ? c.primary : c.line
                        HoverHandler { id: chh; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: { settingsPanel.row = settingRow.index; win.setting(settingRow.modelData.key, choice.modelData[0]) } }
                        Text { id: choiceText; anchors.centerIn: parent; text: choice.modelData[1]; color: choice.on ? c.title : c.dim; font.family: c.font; font.pixelSize: Theme.size.small }
                    }
                }
            }
            Text { width: parent.width; wrapMode: Text.Wrap; text: settingRow.modelData.hint; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption }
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
}
