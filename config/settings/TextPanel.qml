import QtQuick
import qs
import qs.kit

// What a text row takes (SettingsPage.qml's kind "text"), in a panel: its value picked, so typing replaces it. ⏎ saves, Esc
// or a click outside doesn't. The kit's AppPrompt closes on any answer; here a text the setting refuses stays to be put
// right, under why, and a password's letters don't show. closed() comes out either way, for the keys to go back.
AppPanel {
    id: root
    property var asks: ({})                 // the row's control as it was opened
    property string title: ""
    property string wrong: ""
    readonly property bool secret: asks.secret === true
    signal closed()
    visible: false
    cardWidth: Math.min(480, width - 40)
    cardTop: 0.22
    padX: width < 480 ? 20 : 32
    padY: 32
    footerGap: 10
    spacing: 14
    onOutsideTapped: done()

    function ask(name, control) {
        asks = control
        title = control.title || name
        wrong = ""
        field.text = secret ? "" : control.value || ""
        visible = true
        field.input.forceActiveFocus()
        field.input.selectAll()
    }
    function done() {
        visible = false
        field.text = ""                     // a password isn't kept
        closed()
    }
    function save() {
        // A paste may bring line breaks, which the one line doesn't show: the copied line's end goes, one inside a password is
        // told rather than changed. A password's spaces are its own
        const line = field.text.replace(/[\r\n]+$/, ""), text = secret ? line : line.replace(/[\r\n]+/g, " ").trim()
        if (text === "") return
        if (/[\r\n]/.test(text)) { wrong = "It has a line break in it"; return }
        wrong = asks.check && asks.check(text) || ""
        if (wrong !== "") return
        const same = !secret && text === asks.value, save = asks.save
        done()
        if (!same) save(text)
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.title
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }
    AppField {
        id: field
        width: parent.width
        c: root.c
        large: true
        input.echoMode: root.secret ? TextInput.Password : TextInput.Normal
        onTextChanged: root.wrong = ""
        onAccepted: root.save()
        onEscaped: root.done()
    }
    Text {
        visible: text !== ""
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.wrong || root.asks.hint || ""
        color: root.wrong ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; label: root.asks.action || "Save"; cap: "⏎"; onClicked: root.save() }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.done() }
    }
}
