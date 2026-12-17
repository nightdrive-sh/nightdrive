import QtQuick
import qs
import qs.kit

// A line's label in the editor (mobile, home, work…): the kit's AppSelect (#4967). A click, or Space, Return or ↓ on it,
// opens the labels to pick from (← → step through them in place, as every AppSelect's), and Custom… turns it into an
// AppField to type one in (Apple's own, "Cottage"): Return or Esc there keeps what was typed. It edits target.label in
// place, as EditField does. Esc and ⌘⏎ on it are the editor's (leave, save), so the select passes them on.
FocusScope {
    id: root
    required property QtObject c
    property var target: ({})
    property var options: []
    readonly property bool open: select.isOpen
    property bool typing: false         // Custom…: the label is a field to type in
    // What it shows: target.label is a plain JS value, which tells no binding when it changes
    property string label: ""
    // The card's own label as it came: kept among the options, so ← → past it don't lose it (review, #4967)
    property string own: ""
    function take() { label = own = target ? target.label || "" : "" }
    onTargetChanged: take()
    Component.onCompleted: take()
    onLabelChanged: select.picked = label
    implicitWidth: 96; implicitHeight: select.implicitHeight
    readonly property string customId: "\u0001custom"      // no label's name: Custom… itself

    function startTyping() {
        typing = true
        custom.text = label
        custom.input.forceActiveFocus()
        custom.input.selectAll()
    }
    function stopTyping() {
        if (!typing) return
        typing = false
        select.picked = label
        select.forceActiveFocus()
    }
    // ⏎ opens the menu, as before the kit's select; with ⌘ or Ctrl it goes on to the editor (save)
    Keys.onPressed: e => {
        if (root.typing || (e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter)) return
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
        if (!e.isAutoRepeat) select.open()
        e.accepted = true
    }

    AppSelect {
        id: select
        visible: !root.typing
        focus: true
        width: root.width
        c: root.c
        passesKeys: true
        placeholder: "label"
        searchFrom: 99                  // a short list of words: ↑ ↓ and ⏎, as before, no search line
        // A label of the card's own that isn't among the usual ones is one too, so the select can show it
        options: {
            const names = root.options.slice()
            for (const n of [root.own, root.label]) if (n && names.indexOf(n) < 0) names.push(n)
            return names.map(n => ({ id: n, name: n })).concat([{ id: root.customId, name: "Custom…" }])
        }
        onPickedChanged: {
            if (picked === root.customId) root.startTyping()
            else if (picked !== root.label) root.target.label = root.label = picked
        }
    }
    AppField {
        id: custom
        visible: root.typing
        width: root.width
        c: root.c
        onTextChanged: if (root.typing) root.target.label = root.label = text
        onAccepted: root.stopTyping()
        onEscaped: root.stopTyping()
        // Kept when the field is left by Tab or a click
        Connections {
            target: custom.input
            function onActiveFocusChanged() { if (!custom.input.activeFocus && root.typing) { root.typing = false; select.picked = root.label } }
        }
    }
}
