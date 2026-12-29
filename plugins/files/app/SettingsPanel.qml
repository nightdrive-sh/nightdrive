import QtQuick
import qs
import qs.kit

// Files' settings (⌘,, the sidebar title's gear, `files settings`): one row per choice, as Mail's; ←/→ or a click
// changes it, ↑/↓ go between rows, Esc or ⌘, closes. FilesSettings keeps the settings themselves (settings.json), shared by
// every window, so a change shows in all of them at once.
AppPanel {
    id: panel
    required property var win             // FilesWindow: settings, setting(), showSettings, look
    readonly property var settingRows: [
        { key: "layout", title: "Layout", choices: [["normal", "Normal"], ["compact", "Compact"]],
          hint: "Normal rows are taller and easier to click; compact ones fit more files in the window" },
        // What asks: FileActions' trashPaths
        { key: "trashAsk", title: "Ask before moving to the trash", choices: [["always", "Always"], ["keys", "Except ⌘⌫"], ["never", "Never"]],
          hint: "⌘Z brings files back. Home's own folders, the sidebar's and deleting for good are always asked about" }
    ]
    property bool up: false                // showSettings, once this is made (FilesPanels)
    visible: up
    c: win.look
    cardWidth: Math.min(480, parent ? parent.width - 32 : 480)
    spacing: 28
    property int row: 0
    onVisibleChanged: if (visible) forceActiveFocus()
    onOutsideTapped: win.showSettings = false
    Keys.onPressed: e => {
        const r = settingRows[row]
        const i = r.choices.findIndex(ch => ch[0] === win.settings[r.key])
        if (e.key === Qt.Key_Escape) win.showSettings = false
        else if (e.key === Qt.Key_Down) row = Math.min(row + 1, settingRows.length - 1)
        else if (e.key === Qt.Key_Up) row = Math.max(row - 1, 0)
        else if (e.key === Qt.Key_Left && i > 0) win.setting(r.key, r.choices[i - 1][0])
        else if (e.key === Qt.Key_Right && i < r.choices.length - 1) win.setting(r.key, r.choices[i + 1][0])
        else return
        e.accepted = true
    }
    Text {
        width: parent.width
        text: "Settings"
        color: panel.c.title; font.family: panel.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }
    Repeater {
        model: panel.settingRows
        delegate: Column {
            id: settingRow
            required property var modelData
            required property int index
            width: parent.width
            spacing: 10
            Text { text: modelData.title; color: index === panel.row ? panel.c.title : panel.c.text; font.family: panel.c.font; font.pixelSize: Theme.size.body }
            // The kit's segmented switch (#4963): the panel's own ← → keys pick, as before; its frame in the theme's
            // colour on the row the keys are on
            AppSegments {
                c: panel.c
                large: true
                options: settingRow.modelData.choices.map(ch => ({ label: ch[1] }))
                current: settingRow.modelData.choices.findIndex(ch => ch[0] === panel.win.settings[settingRow.modelData.key])
                border.color: panel.activeFocus && settingRow.index === panel.row ? panel.c.primary : panel.c.line
                onPicked: i => { panel.row = settingRow.index; panel.win.setting(settingRow.modelData.key, settingRow.modelData.choices[i][0]) }
            }
            Text { width: parent.width; wrapMode: Text.Wrap; text: settingRow.modelData.hint; color: panel.c.faint; font.family: panel.c.font; font.pixelSize: Theme.size.caption }
        }
    }
    AppButton {
        c: panel.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: panel.win.showSettings = false
    }
}
