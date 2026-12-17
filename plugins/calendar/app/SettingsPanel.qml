import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Settings (⌘,, `calendar settings`): the reminders' notifications on or off, the reminder a timed event without one
// of its own gets, and the notification with Join a minute before a meeting (#3444); then the Google accounts
// (GoogleAccounts, #4081), whose rows the same ↑ ↓ reach: ⏎ signs in again or adds, ⌫ removes. One row per choice, as
// Mail's: ↑ ↓ a row (the kit's row ground shows it, #4966), ← → or a click changes it (⏎ opens the default reminder's
// list), Esc or ⌘, closes. The choices are the kit's: segments for two, a select for the seven reminders. The settings
// are the command's (`calendar reminders`, lib/settings.py), which the reminders' timer reads too: read from it on
// open and after each change, so the panel shows what the timer will do.
AppPanel {
    id: root
    required property var app
    property var settings: ({ reminders: true, default_reminder: null, join_notice: true })
    property int row: 0
    required property QtObject signIn       // GoogleSignIn: the accounts' Sign in again
    readonly property int rows: settingRows.length + google.count
    signal closed()
    signal addGoogle(var names)             // the Add panel, told the names already taken
    signal removeGoogle(var account)
    readonly property var settingRows: [
        { key: "reminders", title: "Reminders", choices: [[true, "On"], [false, "Off"]],
          hint: "An event's reminders as notifications, with Open and Snooze (and Join for a meeting), also with the window closed" },
        { key: "default_reminder", title: "An event without a reminder",
          choices: [[null, "None"], [0, "At the start"], [5, "5 min"], [10, "10 min"], [15, "15 min"], [30, "30 min"], [60, "1 hour"]], select: true,
          hint: "Before an event with a time that has no reminder of its own (all-day ones get none)" },
        { key: "join_notice", title: "A minute before a meeting", choices: [[true, "Notify, with Join"], [false, "Nothing"]],
          hint: "An event with a Teams, Meet, Zoom or Webex link: a notification with Join, unless its own reminder comes then" }
    ]
    visible: false
    cardWidth: Math.min(520, width - 24)
    spacing: 24

    function open() { row = 0; load(); visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }
    function load() { reader.running = true; google.load() }
    // A choice shows at once, so a second ← → goes on from it; one made while the last is still being written waits
    // for it (the latest only), rather than being dropped
    property var pending: null
    function set(key, value) {
        const shown = Object.assign({}, settings); shown[key] = value; settings = shown
        if (writer.running) { pending = { key: key, value: value }; return }
        writer.command = [app.command, "reminders", "--json"].concat(
            key === "reminders" ? [value ? "on" : "off"] : key === "join_notice" ? ["join", value ? "on" : "off"]
                : ["default", value === null ? "none" : String(value)])
        writer.running = true
    }

    Process {
        id: reader
        command: [root.app.command, "reminders", "--json"]
        // A write's own refresh (ipc refresh → load()) would put back the value before a choice still being written
        stdout: StdioCollector { onStreamFinished: { if (root.pending || writer.running) return; try { root.settings = JSON.parse(text).settings } catch (e) {} } }
    }
    Process {
        id: writer
        // With a choice waiting, the written one would only flash back before it
        stdout: StdioCollector { onStreamFinished: { if (root.pending) return; try { root.settings = JSON.parse(text).settings } catch (e) {} } }
        stderr: StdioCollector { onStreamFinished: if (text.trim()) root.app.say(text.trim().split("\n").pop(), false, true) }
        // A failed write (no choice waiting) shows what is saved again, not the choice shown before it
        onExited: code => {
            if (root.pending) { const p = root.pending; root.pending = null; root.set(p.key, p.value) }
            else if (code !== 0) reader.running = true
        }
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const r = settingRows[row]      // undefined on an account's row
        const i = r ? r.choices.findIndex(ch => ch[0] === settings[r.key]) : -1
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape || (ctrl && e.key === Qt.Key_Comma)) close()
        else if (e.key === Qt.Key_Down || e.key === Qt.Key_J || e.key === Qt.Key_Tab) row = Math.min(row + 1, rows - 1)
        else if (e.key === Qt.Key_Up || e.key === Qt.Key_K || e.key === Qt.Key_Backtab) row = Math.max(row - 1, 0)
        else if (!r && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) google.activate()
        else if (!r && (e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace)) google.remove()
        else if (!r) return
        else if (r.select && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space)) { if (!e.isAutoRepeat) defaultPick.open() }
        else if ((e.key === Qt.Key_Left || e.key === Qt.Key_H) && i > 0) set(r.key, r.choices[i - 1][0])
        else if ((e.key === Qt.Key_Right || e.key === Qt.Key_L) && i < r.choices.length - 1) set(r.key, r.choices[i + 1][0])
        else return
        e.accepted = true
    }

    Text { width: parent.width; text: "Settings"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    // A setting's row: its title, its control and its hint on the kit's row ground, lit where the keys are
    component SettingRow: Rectangle {
        id: sr
        required property int index
        required property var modelData
        default property alias content: control.data
        readonly property bool here: root.row === index
        width: parent.width
        height: body.implicitHeight + 20
        radius: root.c.radius
        color: root.c.rowFill(false, here, false, false)
        border.color: root.c.rowLine(false, here, false, true)
        border.width: root.c.rowFramed(here, true) ? 2 : 1
        // The others mean nothing while the reminders are off: dimmed, still changeable
        opacity: index > 0 && !root.settings.reminders ? 0.5 : 1
        TapHandler { onTapped: root.row = sr.index }
        Column {
            id: body
            x: 12; y: 10; width: parent.width - 24
            spacing: 8
            Text { text: sr.modelData.title; color: sr.here ? root.c.title : root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body }
            Item { id: control; width: parent.width; implicitHeight: childrenRect.height; height: implicitHeight }
            Text { width: parent.width; wrapMode: Text.Wrap; text: sr.modelData.hint
                   color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption }
        }
    }
    // z: a segment's tip and the select's menu hang over the rows after them
    Column {
        z: 2
        width: parent.width
        spacing: 6
        SettingRow { index: 0; modelData: root.settingRows[0]; z: 3; Segments { setting: 0 } }
        SettingRow {
            index: 1; modelData: root.settingRows[1]; z: 2
            AppSelect {
                id: defaultPick
                c: root.c
                width: Math.min(parent.width, 240)
                activeFocusOnTab: false
                readonly property var r: root.settingRows[1]
                options: r.choices.map(ch => ({ id: String(ch[0]), name: ch[1] }))
                picked: String(root.settings.default_reminder)
                // The menu's pick (or h l, should it keep the keys) is saved, and the select follows the settings again
                onPickedChanged: {
                    const ch = r.choices.find(x => String(x[0]) === picked)
                    if (ch && ch[0] !== root.settings.default_reminder) { root.row = 1; root.set(r.key, ch[0]) }
                    picked = Qt.binding(() => String(root.settings.default_reminder))
                }
                // Back from its menu, the keys go to the panel's rows, not the field
                onActiveFocusChanged: if (activeFocus && !isOpen) root.forceActiveFocus()
            }
        }
        SettingRow { index: 2; modelData: root.settingRows[2]; z: 1; Segments { setting: 2 } }
    }
    // A setting of two as the kit's segments
    component Segments: AppSegments {
        required property int setting
        readonly property var r: root.settingRows[setting]
        c: root.c
        options: r.choices.map(ch => ({ label: ch[1] }))
        current: Math.max(0, r.choices.findIndex(ch => ch[0] === root.settings[r.key]))
        onPicked: i => { root.row = setting; root.set(r.key, r.choices[i][0]) }
    }
    GoogleAccounts {
        id: google
        width: parent.width
        c: root.c
        app: root.app
        signIn: root.signIn
        current: root.row - root.settingRows.length
        onPicked: i => root.row = root.settingRows.length + i
        onAddAsked: root.addGoogle(accounts.map(a => a.name))
        onRemoveAsked: a => root.removeGoogle(a)
    }
    // Close as the kit's answers are (#4970), its Esc a cap, rather than an esc cap alone in the header
    AppButton {
        c: root.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: root.close()
    }
}
