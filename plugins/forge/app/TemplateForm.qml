import QtQuick
import qs
import qs.kit

// A template's settings (#4848): every field of its model, its sizes and its text, in a card over the page. It replaced
// the sidebar beside the bed: the bed keeps the page's width and size under it, and what the card leaves in sight shows a
// change as it is typed. Settings or e opens it, Esc in a field or its ✕ closes it; ⏎ in a field prints, ⌘⏎ only to the library.
Rectangle {
    id: card
    required property QtObject c
    required property var page              // TemplatePage: go(), save()
    required property var form              // Form.qml
    signal closed()                         // the keys go back to the page
    visible: false
    color: c.solid
    border.color: c.line; border.width: 1
    radius: 14
    readonly property int pad: width < 420 ? 16 : 22
    readonly property real fullHeight: flick.y + column.height + pad + (problem.visible ? problem.height + 10 : 0)

    // The fields as they are drawn: only others are drawn anew, as Claude changes the template while one is typed in
    property var shown: []
    readonly property var fieldsOf: form.template ? form.template.fields : []
    onFieldsOfChanged: {
        const next = fieldsOf
        if (JSON.stringify(next) === JSON.stringify(shown)) return
        let at = -1
        for (let i = 0; i < fields.count; i++) if (fields.itemAt(i) && fields.itemAt(i).input.activeFocus) at = i
        const id = at >= 0 ? shown[at].id : ""
        shown = next
        if (id) focusAt(Math.max(0, next.findIndex(f => f.id === id)))
    }
    function open(i) { visible = true; focusAt(i || 0) }
    function close() { if (!visible) return; visible = false; closed() }
    // The page went (Back, printed, another view): shut with it, the keys already elsewhere
    function hide() { visible = false }
    function focusAt(i) {
        const f = fields.itemAt(Math.max(0, Math.min(fields.count - 1, i)))
        if (f) { f.input.forceActiveFocus(); f.input.selectAll() }
    }
    // A click on the card is the card's, not the bed's under it
    MouseArea { anchors.fill: parent; onWheel: w => w.accepted = true }

    Text {
        id: title
        x: card.pad; y: card.pad - 4
        text: "Settings"
        font.family: card.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
        color: card.c.title
    }
    AppIconButton {
        anchors.right: parent.right; anchors.rightMargin: card.pad - 8
        anchors.verticalCenter: title.verticalCenter
        c: card.c; glyph: "x"; glyphSize: 16; tip: "Close"; keys: "Esc"; tipAlign: "right"
        onClicked: card.close()
    }
    Flickable {
        id: flick
        TouchScroll { view: flick }
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: title.bottom; anchors.topMargin: 14
        anchors.bottom: problem.visible ? problem.top : parent.bottom
        anchors.bottomMargin: problem.visible ? 10 : card.pad
        contentHeight: column.height
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        function showField(f) {
            contentY = Math.max(0, Math.min(Math.max(f.y, 0), Math.max(contentY, f.y + f.height + 8 - height)))
        }
        Column {
            id: column
            x: card.pad; width: card.width - 2 * card.pad
            spacing: 14
            Repeater {
                id: fields
                model: card.shown
                AppField {
                    id: field
                    required property var modelData
                    required property int index
                    readonly property bool number: modelData.kind === "number"
                    width: column.width
                    c: card.c
                    label: modelData.label
                    hint: !number ? "" : modelData.hint === "mm" || !modelData.hint ? modelData.min + " to " + modelData.max + (modelData.hint ? " mm" : "") : modelData.hint
                    input.maximumLength: number ? 8 : modelData.most
                    input.onTextEdited: card.form.set(modelData.id, text)
                    input.onActiveFocusChanged: if (input.activeFocus) flick.showField(field)
                    onAccepted: card.page.go()
                    onEscaped: card.close()
                    // ↑ ↓ change a number, and go between the fields from a text; Tab goes everywhere
                    keyFilter: e => {
                        const by = e.key === Qt.Key_Up ? 1 : e.key === Qt.Key_Down ? -1 : 0
                        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
                        if (by && number) card.form.step(modelData, by)
                        else if (by) card.focusAt(index - by)
                        else if (ctrl && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) { if (!e.isAutoRepeat) card.page.save(false) }
                        else return
                        e.accepted = true
                    }
                    // Set by a step or another print too: a binding on text would end at the first letter typed
                    readonly property string value: card.form.values[modelData.id] || ""
                    onValueChanged: if (text !== value) text = value
                    Component.onCompleted: text = value
                }
            }
        }
    }
    // A value OpenSCAD refused: said under the fields, where it was typed
    Text {
        id: problem
        visible: card.form.error !== ""
        x: card.pad; width: card.width - 2 * card.pad
        anchors.bottom: parent.bottom; anchors.bottomMargin: card.pad
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: card.form.error
        font.family: card.c.font; font.pixelSize: Theme.size.small
        color: card.c.danger
    }
}
