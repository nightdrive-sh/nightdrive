import QtQuick
import qs
import qs.kit
import "ActionRows.js" as Rows

// An action changed or removed (#5013): its name, what it runs, its group, folder and whether it asks first. A new one
// is planned with Claude instead (ActionsMenu's New action…). It stays until the
// change is kept, so one refused (a folder that isn't there) doesn't lose what was written. ⌘⏎ saves, or ⏎ in a one-line field, Esc doesn't.
AppPanel {
    id: root
    property var action: null
    readonly property string kind: action ? action.kind : "command"
    signal saved(var action, var changes)
    signal removed(var action)
    signal closed()
    visible: false
    cardWidth: Math.min(560, parent ? parent.width - 32 : 560)
    spacing: 14

    function open(a) {
        action = a
        nameField.text = a.name
        what.text = a.kind === "claude" ? a.instruction : a.command
        groupField.text = a.group
        dirField.text = a.own_dir || ""
        asks.on = !!a.confirm
        terminal.on = !!a.terminal
        result.on = !!a.show_result
        visible = true
        nameField.input.forceActiveFocus()
        nameField.input.selectAll()
    }
    function close() { visible = false; closed() }
    function save() {
        const name = nameField.text.trim(), said = what.text.trim()
        if (!name) { nameField.input.forceActiveFocus(); return }
        if (!said) { what.input.forceActiveFocus(); return }
        const form = { name: name, group: groupField.text.trim(), confirm: asks.on }
        if (kind === "claude") form.instruction = said
        else form.command = said
        if (kind !== "build") form.own_dir = dirField.text.trim()
        if (kind === "command") form.terminal = terminal.on
        if (kind !== "claude") form.show_result = result.on && !terminal.on
        const changes = Rows.edits(action, form)
        if (changes.length) saved(action, changes)
        else close()
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape) close()
        else if (ctrl && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) { if (!e.isAutoRepeat) save() }
        else return
        e.accepted = true
    }

    Text { textFormat: Text.PlainText; text: root.kind === "build" ? "Edit build" : "Edit action"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    AppField {
        id: nameField
        width: parent.width
        c: root.c
        label: "Name"
        input.maximumLength: 60         // action_store.py NAME_MAX
        onAccepted: root.save()
        onEscaped: root.close()
    }
    AppTextArea {
        id: what
        width: parent.width
        c: root.c
        label: root.kind === "claude" ? "What Claude does" : "Command"
        boxHeight: 92
        onSave: root.save()
        onEscaped: root.close()
    }
    AppField {
        id: groupField
        width: parent.width
        c: root.c
        label: "Group"
        hint: "its heading in the menu, or none"
        input.maximumLength: 40         // GROUP_MAX
        onAccepted: root.save()
        onEscaped: root.close()
    }
    AppField {
        id: dirField
        visible: root.kind !== "build"  // a build runs in its repo's checkout
        width: parent.width
        c: root.c
        label: "Folder"
        hint: "the project's when empty"
        onAccepted: root.save()
        onEscaped: root.close()
    }
    AppCheck { id: asks; c: root.c; label: "Ask before each run"; onAccepted: root.save() }
    AppCheck { id: terminal; visible: root.kind === "command"; c: root.c; label: "Run in a terminal window"; onAccepted: root.save() }
    // What it prints is what it is run for: else a line says it is done, with Show (#5050)
    AppCheck { id: result; visible: root.kind !== "claude" && !terminal.on; c: root.c; label: "Show the result when done"; onAccepted: root.save() }
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: "Save"; cap: "Ctrl⏎"; onClicked: root.save() }
        AppButton { c: root.c; large: true; panelAnswer: true; glyph: "trash-2"; label: "Remove"; onClicked: root.removed(root.action) }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.close() }
    }
}
