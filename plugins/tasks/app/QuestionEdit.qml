import QtQuick
import qs.kit

// One of Ask's questions written (SettingsPanel, #3930): its title, the menu's line, and what Claude is asked, which
// may name the task as {n}. A new one opens empty; the prompt left empty is the title. ⏎ in the title or ⌘⏎ saves,
// Esc cancels. then(title, prompt) gets them; the settings save the list.
AppPanel {
    id: root
    signal closed()
    visible: false
    cardWidth: Math.min(560, parent ? parent.width - 32 : 560)
    spacing: 16
    property var then: null
    property bool isNew: false

    function open(q, done) {
        isNew = !q
        titleField.text = q ? q.title : ""
        promptField.text = q ? q.prompt : ""
        then = done
        visible = true
        titleField.input.forceActiveFocus()
        titleField.input.selectAll()
    }
    function close() { visible = false; closed() }
    function save() {
        const title = titleField.text.trim()
        if (!title) { titleField.input.forceActiveFocus(); return }
        const done = then
        close()
        done(title, promptField.text.trim())
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape) close()
        else return
        e.accepted = true
    }

    Text { text: root.isNew ? "New question" : "Edit question"; color: root.c.title; font.family: root.c.font; font.pixelSize: 15; font.weight: Font.Medium }
    AppField {
        id: titleField
        width: parent.width
        c: root.c
        label: "Title"
        hint: "the Ask menu's line"
        input.maximumLength: 60       // ask.py MAX_TITLE
        onAccepted: root.save()
        onEscaped: root.close()
    }
    AppTextArea {
        id: promptField
        width: parent.width
        c: root.c
        label: "What Claude is asked"
        boxHeight: 120
        onSave: root.save()
        onEscaped: root.close()
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: "{n} is the task's number. Left empty, Claude is asked the title. Claude only reads: a change it proposes waits for your Allow."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: 11
    }
    Row {
        anchors.right: parent.right
        spacing: 10
        AppPanelButton { c: root.c; keys: ["Esc"]; label: "Cancel"; onClicked: root.close() }
        AppPanelButton { c: root.c; keys: ["Ctrl", "Enter"]; label: "Save"; strong: true; onClicked: root.save() }
    }
}
