import QtQuick
import qs
import qs.kit

// A template filled in (#4586): its fields, and the model they give on the bed, which follows as they are typed. ⏎ in any
// field prints it: it goes to the library as any print, and Forge asks about the bed. Opened from a print made from a
// template, its fields are that print's and ⏎ saves them. In a narrow window the bed is over the fields, as ModelPage's.
Item {
    id: page
    required property QtObject c
    required property var store
    required property var form              // Form.qml
    property bool working: false            // Claude is at it (TemplateDesk)
    property bool asks: false               // it waits for an answer
    property bool claudeButton: false        // the button that brings Claude beside it
    signal toClaude()
    signal back()
    signal done(var p, bool printIt)        // the print as the library has it now
    readonly property var t: form.template
    readonly property bool editing: form.printId !== ""
    readonly property bool canPrint: !editing && !store.printing
    readonly property bool empty: !t || t.fields.length === 0       // being designed: no model yet, and no fields
    readonly property bool ready: !empty && !form.saving && form.error === ""
    readonly property bool stacked: width < 620
    readonly property int sideWidth: Math.min(360, Math.max(300, width * 0.38))

    // The fields as they are drawn: only others are drawn anew, as Claude changes the template while one is typed in
    property var shown: []
    onTChanged: {
        const next = t ? t.fields : []
        if (JSON.stringify(next) === JSON.stringify(shown)) return
        let at = -1
        for (let i = 0; i < fields.count; i++) if (fields.itemAt(i) && fields.itemAt(i).input.activeFocus) at = i
        const id = at >= 0 ? shown[at].id : ""
        shown = next
        if (id) focusAt(Math.max(0, next.findIndex(f => f.id === id)))
    }
    function focusFirst() { focusAt(0) }
    function focusAt(i) {
        const f = fields.itemAt(Math.max(0, Math.min(fields.count - 1, i)))
        if (f) { f.input.forceActiveFocus(); f.input.selectAll() }
    }
    function lookAgain() { stage.reset() }
    function save(printIt) { if (ready) form.save(d => page.done(d, printIt)) }
    function go() { save(canPrint) }

    AppPageHeader {
        id: head
        width: parent.width
        c: page.c
        title: page.t ? page.t.name : "Your own model"
        subtitle: page.form.made ? page.form.made.size.map(n => Math.round(n)).join(" × ") + " mm" : " "
        AppIconButton {
            c: page.c; visible: page.claudeButton
            glyph: "sparkles"; glyphSize: 16; tip: page.t && page.t.own ? "Change it with Claude" : "Change a copy with Claude"; keys: "⌘J"; tipAlign: "right"
            onClicked: page.toClaude()
        }
    }
    AppIconButton {
        x: head.indent - width - 4
        y: head.nameItem.y + (head.nameItem.height - height) / 2
        c: page.c; glyph: "arrow-left"; glyphSize: 16; tip: "Back"; keys: "Esc"
        onClicked: page.back()
    }

    Stage {
        id: stage
        anchors.left: parent.left; anchors.top: head.bottom; anchors.topMargin: 12
        width: page.stacked || page.empty ? parent.width : parent.width - page.sideWidth
        height: page.stacked && !page.empty ? Math.max(150, (parent.height - y) * 0.36) : parent.height - y
        c: page.c
        steady: true
        mesh: page.form.made ? page.form.made.mesh : ""
        size: page.form.made ? page.form.made.size : [0, 0, 0]
        layout: page.form.made ? page.form.made.layout : null
        opacity: page.form.error ? 0.35 : 1             // the model is of the fields before
    }
    // Another template is looked at from the start; the same one changed by Claude from where it was
    readonly property string of: t ? t.id + " " + form.printId : ""
    onOfChanged: stage.reset()
    Text {
        visible: page.empty
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 28
        width: Math.min(parent.width - 2 * head.indent, 420)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: page.form.error || (page.asks ? "Claude has a question first" : page.working ? "Claude is designing it. The model comes here, with its sizes to change." : "No model yet: tell Claude what you need")
        font.family: page.c.font; font.pixelSize: Theme.size.body
        color: page.form.error ? page.c.danger : page.c.dim
    }
    Rectangle { visible: !page.stacked && !page.empty; x: stage.width; anchors.top: stage.top; anchors.bottom: parent.bottom; width: 1; color: page.c.divider }

    Item {
        id: side
        visible: !page.empty
        readonly property int pad: page.stacked ? head.indent : 20
        x: page.stacked ? 0 : stage.width + 1
        y: page.stacked ? stage.y + stage.height + 8 : stage.y
        width: parent.width - x
        height: parent.height - y

        Flickable {
            id: flick
            TouchScroll { view: flick }
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: foot.top
            contentHeight: column.height + 16
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            function showField(f) {
                contentY = Math.max(0, Math.min(Math.max(f.y, 0), Math.max(contentY, f.y + f.height + 8 - height)))
            }
            Column {
                id: column
                x: side.pad; width: side.width - 2 * side.pad
                spacing: 14
                Repeater {
                    id: fields
                    model: page.shown
                    AppField {
                        id: field
                        required property var modelData
                        required property int index
                        readonly property bool number: modelData.kind === "number"
                        width: column.width
                        c: page.c
                        label: modelData.label
                        hint: !number ? "" : modelData.hint === "mm" || !modelData.hint ? modelData.min + " to " + modelData.max + (modelData.hint ? " mm" : "") : modelData.hint
                        input.maximumLength: number ? 8 : modelData.most
                        input.onTextEdited: page.form.set(modelData.id, text)
                        input.onActiveFocusChanged: if (input.activeFocus) flick.showField(field)
                        onAccepted: page.go()
                        onEscaped: page.back()
                        // ↑ ↓ change a number, and go between the fields from a text; Tab goes everywhere
                        keyFilter: e => {
                            const by = e.key === Qt.Key_Up ? 1 : e.key === Qt.Key_Down ? -1 : 0
                            const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
                            if (by && number) page.form.step(modelData, by)
                            else if (by) page.focusAt(index - by)
                            else if (ctrl && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) { if (!e.isAutoRepeat) page.save(false) }
                            else return
                            e.accepted = true
                        }
                        // Set by a step or another print too: a binding on text would end at the first letter typed
                        readonly property string value: page.form.values[modelData.id] || ""
                        onValueChanged: if (text !== value) text = value
                        Component.onCompleted: text = value
                    }
                }
            }
        }

        Column {
            id: foot
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.leftMargin: side.pad; anchors.rightMargin: side.pad; anchors.bottomMargin: page.stacked ? 14 : 20
            topPadding: 10
            spacing: 10
            Text {
                visible: text !== ""
                width: parent.width
                wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: page.form.error || (page.form.made ? (page.working ? "Claude is at it: this is the one before" : "") : "Making the model…")
                font.family: page.c.font; font.pixelSize: Theme.size.small
                color: page.form.error ? page.c.danger : page.c.dim
            }
            AppButton {
                width: parent.width
                c: page.c; large: true; strong: true
                glyph: page.canPrint ? "printer" : page.editing ? "check" : "library"
                label: page.form.saving ? "Making it…" : page.canPrint ? "Print" : page.editing ? "Save" : "Add to the library"; cap: enabled ? "⏎" : ""
                enabled: page.ready
                onClicked: page.go()
            }
            AppButton {
                visible: page.canPrint
                width: parent.width
                c: page.c; large: true
                glyph: "library"; label: "Add to the library"; cap: "⌘⏎"
                enabled: page.ready
                onClicked: page.save(false)
            }
        }
    }
}
