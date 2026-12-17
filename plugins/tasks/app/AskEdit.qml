import QtQuick
import qs
import qs.kit

// The Ask menu's rows edited (Edit… at the menu's foot, #3980; they were in Settings, #3930): Create plan and the
// questions, and the user's own, in their order, each a question, a plan or work (AskRowEdit). Each change is saved at
// once, the whole list (`cli.py ask --set-questions -`, ask.py: ~/.config/nightdrive/tasks/ask.json, whose questions
// Claude's tasks_ask reads too), and the menu takes what comes back. ↑ ↓ pick, ⏎ or e edits, n adds after the picked
// one, d or Del removes (Undo in the message), ⌥↑ ⌥↓ move; the pointer has the same as buttons on the row it is on.
// Reset brings the shipped rows back.
AppPanel {
    id: root
    required property var cli
    required property var toast
    required property var askMenu       // AskMenu: its rows, replaced on each save
    required property var editor        // AskRowEdit
    signal closed()
    visible: false
    cardWidth: Math.min(600, parent ? parent.width - 32 : 600)
    spacing: 14

    property var questions: []
    property int current: 0

    // row: one to edit at once, over the list (TasksIpc's editAsk, for screenshots)
    function open(row) {
        cli.run(["ask", "--json", "--questions"], d => {
            if (!d) return
            questions = d
            current = Math.max(0, Math.min(row >= 0 ? row : current, d.length - 1))
            if (row >= 0) edit(current)
        })
        visible = true
        forceActiveFocus()
    }
    function close() { visible = false; closed() }

    // The whole list saved; what comes back (keys given to new ones) is the truth. undo: the list before, for the message.
    // The list shows at once, so a second move or edit before the answer builds on the first rather than on the list
    // before it (#4768); only the last save's answer is taken, as one before it would undo what came after. A failed
    // one goes back to the list last saved
    property int saving: 0
    property var saved: []
    function save(list, said, undo) {
        if (!saving) saved = questions
        saving++
        questions = list
        current = Math.max(0, Math.min(current, questions.length - 1))
        cli.run(["ask", "--json", "--set-questions", "-"], (d, err) => {
            saving--
            if (!d) toast.show(err, { danger: true })
            else {
                saved = d.questions
                if (said) toast.show(said, undo ? { action: "Undo", run: () => root.save(undo, "") } : {})
            }
            if (saving) return
            questions = saved
            askMenu.questions = saved
            current = Math.max(0, Math.min(current, questions.length - 1))
        }, JSON.stringify(list.map(q => ({ key: q.key, title: q.title, prompt: q.prompt, glyph: q.glyph, mode: q.mode || "ask" }))))
    }
    function edit(i) {
        const q = questions[i]
        if (!q) return
        editor.open(q, r => {
            const list = questions.slice()
            list[i] = Object.assign({}, q, r)
            save(list, "")
        })
    }
    function add() {
        editor.open(null, r => {
            const list = questions.slice()
            const at = questions.length ? current + 1 : 0
            list.splice(at, 0, r)
            current = at
            save(list, "")
        })
    }
    function remove(i) {
        const q = questions[i]
        if (!q) return
        if (questions.length === 1) { toast.show("Keep one row at least: edit this one, or Reset"); return }
        const before = questions
        save(questions.filter((_, j) => j !== i), "Removed " + q.title, before)
    }
    function move(i, by) {
        const to = i + by
        if (to < 0 || to >= questions.length) return
        const list = questions.slice()
        list.splice(to, 0, list.splice(i, 1)[0])
        current = to
        // It and the one it passes slide into their places (#5162)
        slide.move(JSON.stringify(list[to]), () => save(list, ""))
    }
    ListSlide { id: slide; rows: rowColumn; key: item => item.modelData ? JSON.stringify(item.modelData) : undefined }
    function reset() {
        const before = questions
        cli.run(["ask", "--json", "--reset-questions"], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            questions = d.questions; askMenu.questions = d.questions; current = 0
            toast.show("The Ask menu is as Tasks came", { action: "Undo", run: () => root.save(before, "") })
        })
    }
    function modeWord(mode) { return mode === "plan" ? "Plan" : mode === "do" ? "Work" : "Question" }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key, t = e.text
        const alt = e.modifiers & Qt.AltModifier
        if (k === Qt.Key_Escape) close()
        else if (alt && k === Qt.Key_Up) move(current, -1)
        else if (alt && k === Qt.Key_Down) move(current, 1)
        else if (k === Qt.Key_Up || t === "k") current = Math.max(0, current - 1)
        else if (k === Qt.Key_Down || t === "j") current = Math.min(questions.length - 1, current + 1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || t === "e") { if (!e.isAutoRepeat) edit(current) }     // nor the ⏎ still held from saving a row (#4599)
        else if (t === "n") add()
        else if (t === "d" || k === Qt.Key_Delete) remove(current)
        else return
        e.accepted = true
    }

    Text { width: parent.width; text: "Ask menu"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: "The rows of Ask on a task (a), in this order. A question only reads; Plan starts as Create plan does, Work as Do task. Claude's tasks_ask asks the questions by their keys."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }

    Column {
        id: rowColumn
        width: parent.width
        spacing: 2
        Repeater {
            model: root.questions
            delegate: AppRow {
                id: row
                required property var modelData
                required property int index
                readonly property string mode: modelData.mode || "ask"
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
                    width: (tools.visible ? tools.x : modeText.x) - x - 10
                    spacing: 3
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.title; color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.text
                    }
                    // A plan's or work's empty prompt is Tasks' own
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.prompt || (row.mode === "plan" ? "Tasks' own Create plan prompt" : "Tasks' own Do task prompt")
                        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
                        font.italic: !row.modelData.prompt
                    }
                }
                // Its mode at the right, where the tools come under the pointer
                Text {
                    id: modeText
                    visible: !tools.visible
                    anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                    text: root.modeWord(row.mode)
                    color: row.mode === "ask" ? root.c.faint : root.c.primary
                    font.family: root.c.font; font.pixelSize: Theme.size.small
                }
                // The keys' actions for the pointer, on the row it is on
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

    // The answers in the kit's style (#4970): Add row's n and Close's Esc as caps, as PrintPanel's (#4927); Close at
    // the right where a panel's answers are, the edits at the left. The panel keeps them in sight as it scrolls
    Item {
        width: parent.width
        height: closeButton.height
        Row {
            spacing: 8
            AppButton { c: root.c; large: true; glyph: "plus"; label: "Add row"; cap: "n"; tip: "A row of your own, after the picked one"; tipAlign: "left"; onClicked: root.add() }
            AppButton {
                c: root.c; large: true; quiet: true; glyph: "rotate-ccw"; label: "Reset"; tip: "The rows Tasks came with (Undo in the message)"; tipAlign: "left"
                onClicked: root.reset()
            }
        }
        AppButton {
            id: closeButton
            anchors.right: parent.right
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Close"; cap: "Esc"
            onClicked: root.close()
        }
    }
}
