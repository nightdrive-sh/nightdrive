import QtQuick
import qs
import qs.kit

// One row of the Ask menu written (AskEdit, #3930, #3980): its title, the menu's line; its mode, a question (reads
// only), a plan (as Create plan) or work (as Do task); its glyph; and its prompt, which may name the task as {n}. A
// question's prompt left empty is its title; a plan's or work's is Tasks' own alone, which the prompt otherwise
// follows (the task's number, title and note stay in). A new one opens empty, a question. ⏎ in the title or ⌘⏎
// saves, Esc cancels. then(row) gets {title, prompt, mode, glyph}; AskEdit saves the list.
AppPanel {
    id: root
    signal closed()
    visible: false
    cardWidth: Math.min(560, parent ? parent.width - 32 : 560)
    spacing: 16
    property var then: null
    property bool isNew: false
    property int mode: 0
    property string glyph: ""
    readonly property var modes: ["ask", "plan", "do"]
    // The glyphs to pick from: the defaults' and a few more; a row's own other one is kept, shown first
    readonly property var glyphs: ["message-circle-question", "circle-help", "footprints", "circle-check", "split",
                                   "octagon-pause", "link", "lightbulb", "play", "list-checks", "search", "bug",
                                   "wrench", "hammer", "sparkles", "scale", "eye", "rocket"]
    readonly property var shownGlyphs: glyph && glyphs.indexOf(glyph) < 0 ? [glyph].concat(glyphs) : glyphs

    function open(q, done) {
        isNew = !q
        titleField.text = q ? q.title : ""
        promptField.text = q ? q.prompt : ""
        mode = Math.max(0, modes.indexOf(q ? q.mode || "ask" : "ask"))
        glyph = q ? q.glyph || "" : ""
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
        // No glyph picked: ask.py gives the mode's
        done({ title: title, prompt: promptField.text.trim(), mode: modes[mode], glyph: glyph })
    }
    // Each mode's own glyph, which ask.py gives a row without one
    readonly property var modeGlyphs: ["message-circle-question", "lightbulb", "play"]
    // The glyph follows the mode while it is the mode's own (or none): a picked one stays
    function pickMode(i) {
        if (!glyph || glyph === modeGlyphs[mode]) glyph = modeGlyphs[i]
        mode = i
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape) close()
        else return
        e.accepted = true
    }

    Text { text: root.isNew ? "New row" : "Edit row"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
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
    Column {
        width: parent.width
        spacing: 6
        Text { text: "What it does"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body }   // as AppField's label
        AppSegments {
            c: root.c
            current: root.mode
            options: [{ label: "Question", glyph: "message-circle-question", tip: "Claude only reads and answers in the thread" },
                      { label: "Plan", glyph: "lightbulb", tip: "As Create plan: Claude asks first, in plan mode, where the work goes" },
                      { label: "Work", glyph: "play", tip: "As Do task: the work starts" }]
            onPicked: i => root.pickMode(i)
        }
    }
    Column {
        width: parent.width
        spacing: 6
        Text { text: "Icon"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body }
        Flow {
            width: parent.width
            spacing: 2
            Repeater {
                model: root.shownGlyphs
                delegate: Item {
                    id: pick
                    required property string modelData
                    // None picked: the mode's own shows as picked, which ask.py gives it
                    readonly property bool picked: (root.glyph || root.modeGlyphs[root.mode]) === modelData
                    width: btn.width + 4; height: btn.height + 4
                    Rectangle {
                        anchors.fill: parent; radius: 7
                        color: pick.picked ? root.c.sel : "transparent"
                        border.color: pick.picked ? root.c.primary : "transparent"
                    }
                    AppIconButton {
                        id: btn
                        anchors.centerIn: parent
                        c: root.c
                        glyph: pick.modelData
                        glyphSize: 16
                        glyphColor: pick.picked ? root.c.text : root.c.dim
                        onClicked: root.glyph = pick.modelData
                    }
                }
            }
        }
    }
    AppTextArea {
        id: promptField
        width: parent.width
        c: root.c
        label: root.mode === 0 ? "What Claude is asked" : "Added to Tasks' own prompt"
        boxHeight: 110
        onSave: root.save()
        onEscaped: root.close()
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: root.mode === 0
              ? "{n} is the task's number. Left empty, Claude is asked the title. Claude only reads: a change it proposes waits for your Allow."
              : "{n} is the task's number. Tasks' own " + (root.mode === 1 ? "Create plan" : "Do task")
                + " prompt comes first, with the task's number, title and note; this follows it. Left empty, it is that alone."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    Row {
        anchors.right: parent.right
        spacing: 10
        AppPanelButton { c: root.c; keys: ["Esc"]; label: "Cancel"; onClicked: root.close() }
        AppPanelButton { c: root.c; keys: ["Ctrl", "Enter"]; label: "Save"; strong: true; onClicked: root.save() }
    }
}
