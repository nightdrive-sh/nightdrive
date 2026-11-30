import QtQuick
import qs
import qs.kit

// Tasks' settings (⌘,, the sidebar's gear, `tasks settings`, Edit questions… at the foot of the Ask menu): for now
// Ask's questions (#3930), the user's own in their order. Each change is saved at once, the whole list
// (`cli.py ask --set-questions -`, ask.py: ~/.config/nightdrive/tasks/ask.json, which Claude's tasks_ask reads too), and
// the menu takes what comes back. ↑ ↓ pick, ⏎ or e edits, n adds after the picked one, d or Del removes (Undo in the
// message), ⌥↑ ⌥↓ move; the pointer has the same as buttons on the row it is on. Defaults brings the shipped ones back.
AppPanel {
    id: root
    required property var cli
    required property var toast
    required property var askMenu       // AskMenu: its questions, replaced on each save
    required property var editor        // QuestionEdit
    signal closed()
    visible: false
    cardWidth: Math.min(600, parent ? parent.width - 32 : 600)
    spacing: 14

    property var questions: []
    property int current: 0

    function open() {
        cli.run(["ask", "--json", "--questions"], d => { if (d) { questions = d; current = Math.min(current, d.length - 1) } })
        visible = true
        forceActiveFocus()
    }
    function close() { visible = false; closed() }

    // The whole list saved; what comes back (keys given to new ones) is the truth. undo: the list before, for the message
    function save(list, said, undo) {
        cli.run(["ask", "--json", "--set-questions", "-"], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            questions = d.questions
            askMenu.questions = d.questions
            current = Math.max(0, Math.min(current, questions.length - 1))
            if (said) toast.show(said, undo ? { action: "Undo", run: () => root.save(undo, "") } : {})
        }, JSON.stringify(list.map(q => ({ key: q.key, title: q.title, prompt: q.prompt, glyph: q.glyph }))))
    }
    function edit(i) {
        const q = questions[i]
        if (!q) return
        editor.open(q, (title, prompt) => {
            const list = questions.slice()
            list[i] = Object.assign({}, q, { title: title, prompt: prompt || title })
            save(list, "")
        })
    }
    function add() {
        editor.open(null, (title, prompt) => {
            const list = questions.slice()
            const at = questions.length ? current + 1 : 0
            list.splice(at, 0, { title: title, prompt: prompt || title })
            current = at
            save(list, "")
        })
    }
    function remove(i) {
        const q = questions[i]
        if (!q) return
        if (questions.length === 1) { toast.show("Keep one question at least: edit this one, or Defaults"); return }
        const before = questions
        save(questions.filter((_, j) => j !== i), "Removed " + q.title, before)
    }
    function move(i, by) {
        const to = i + by
        if (to < 0 || to >= questions.length) return
        const list = questions.slice()
        list.splice(to, 0, list.splice(i, 1)[0])
        current = to
        save(list, "")
    }
    function defaults() {
        const before = questions
        cli.run(["ask", "--json", "--reset-questions"], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            questions = d.questions; askMenu.questions = d.questions; current = 0
            toast.show("The default questions are back", { action: "Undo", run: () => root.save(before, "") })
        })
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key, t = e.text
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        const alt = e.modifiers & Qt.AltModifier
        if (k === Qt.Key_Escape || (k === Qt.Key_Comma && ctrl)) close()
        else if (alt && k === Qt.Key_Up) move(current, -1)
        else if (alt && k === Qt.Key_Down) move(current, 1)
        else if (k === Qt.Key_Up || t === "k") current = Math.max(0, current - 1)
        else if (k === Qt.Key_Down || t === "j") current = Math.min(questions.length - 1, current + 1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || t === "e") edit(current)
        else if (t === "n") add()
        else if (t === "d" || k === Qt.Key_Delete) remove(current)
        else return
        e.accepted = true
    }

    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; width: parent.width - escHint.width; text: "Settings"; color: root.c.title; font.family: root.c.font; font.pixelSize: 15; font.weight: Font.Medium }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "esc" }
    }

    Column {
        width: parent.width
        spacing: 4
        Text { text: "Ask's questions"; color: root.c.text; font.family: root.c.font; font.pixelSize: 13 }
        Text {
            width: parent.width; wrapMode: Text.Wrap
            text: "The Ask menu on a task (a), in this order. Claude's tasks_ask asks them by their keys too."
            color: root.c.faint; font.family: root.c.font; font.pixelSize: 11
        }
    }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: root.questions
            delegate: AppRow {
                id: row
                required property var modelData
                required property int index
                c: root.c
                width: parent.width
                height: 52
                selected: index === root.current
                HoverHandler { id: hover }
                TapHandler { onTapped: root.current = row.index }
                TapHandler { acceptedButtons: Qt.LeftButton; onDoubleTapped: root.edit(row.index) }
                Text {
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    text: Icons.g(row.modelData.glyph || "message-circle-question"); font.family: Icons.family; font.pixelSize: 16; color: root.c.dim
                }
                Column {
                    x: 40; anchors.verticalCenter: parent.verticalCenter
                    width: (tools.visible ? tools.x : parent.width) - x - 10
                    spacing: 3
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.title; color: root.c.text; font.family: root.c.font; font.pixelSize: 14
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.prompt; color: root.c.faint; font.family: root.c.font; font.pixelSize: 11
                    }
                }
                // The keys' actions for the pointer, on the row it is on (or the picked one)
                Row {
                    id: tools
                    anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                    visible: hover.hovered
                    spacing: 2
                    AppIconButton { c: root.c; glyph: "arrow-up"; tip: "Move up"; keys: "⌥↑"; tipAlign: "right"; visible: row.index > 0; onClicked: { root.current = row.index; root.move(row.index, -1) } }
                    AppIconButton { c: root.c; glyph: "arrow-down"; tip: "Move down"; keys: "⌥↓"; tipAlign: "right"; visible: row.index < root.questions.length - 1; onClicked: { root.current = row.index; root.move(row.index, 1) } }
                    AppIconButton { c: root.c; glyph: "pencil"; tip: "Edit"; keys: "e"; tipAlign: "right"; onClicked: { root.current = row.index; root.edit(row.index) } }
                    AppIconButton { c: root.c; glyph: "trash-2"; tip: "Remove"; keys: "d"; tipAlign: "right"; onClicked: { root.current = row.index; root.remove(row.index) } }
                }
            }
        }
    }

    Row {
        spacing: 8
        AppButton { c: root.c; glyph: "plus"; label: "Add question"; tip: "A question of your own, after the picked one"; keys: "n"; tipAlign: "left"; onClicked: root.add() }
        AppButton {
            c: root.c; quiet: true; glyph: "rotate-ccw"; label: "Defaults"; tip: "The questions Tasks came with (Undo in the message)"; tipAlign: "left"
            onClicked: root.defaults()
        }
    }
}
