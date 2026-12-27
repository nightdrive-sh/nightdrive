import QtQuick
import qs
import qs.kit

// An open route saved with a name, or a saved one renamed or removed (RouteKeep). ⏎ saves, Esc leaves it. One that has been changed
// since it was saved takes the changes, or stays as it is beside a new one.
AppPanel {
    id: root
    property var target: null           // the saved one, null for a new
    property bool altered: false
    property string offered: ""
    property bool on: false
    signal given(var target, string name)
    signal removed(var target)
    signal closed()
    visible: on
    cardWidth: Math.min(500, width - 24)
    spacing: 16
    onOutsideTapped: if (name.text === offered) cancel()     // a click beside it doesn't lose what is written

    function begin(d, words, changed) {
        target = d
        altered = changed
        name.text = offered = words
        on = true
        name.input.forceActiveFocus()
        name.input.selectAll()
    }
    function cancel() { on = false; closed() }
    function answer(d) {
        const words = name.text.trim()
        if (!words) { name.input.forceActiveFocus(); return }
        cancel()
        given(d, words)
    }

    Text {
        textFormat: Text.PlainText
        text: !root.target ? "Save route" : root.altered ? "Save changes to the route" : "Saved route"
        font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        color: root.c.title
    }
    AppField {
        id: name
        width: parent.width
        c: root.c; label: "Name"
        input.maximumLength: 200
        onAccepted: root.answer(root.target)
        onEscaped: root.cancel()
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "check"; label: "Save"; cap: "⏎"
            onClicked: root.answer(root.target)
        }
        AppButton {
            visible: root.target !== null && root.altered
            c: root.c; large: true; panelAnswer: true
            glyph: "plus"; label: "Save as new"
            onClicked: root.answer(null)
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.cancel()
        }
        AppButton {
            visible: root.target !== null
            c: root.c; large: true; quiet: true; panelAnswer: true
            glyph: "trash-2"; label: "Remove"
            onClicked: { const d = root.target; root.cancel(); root.removed(d) }
        }
    }
}
