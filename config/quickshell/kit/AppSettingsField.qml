import QtQuick
import qs
import "SettingsFrame.js" as Frame

// A field under a Settings row's words (its below). ⏎ on the row takes the keys to it; ⏎ in it, or leaving it, saves what is written, and Esc
// takes it back. value is the setting as it is, and saved(text) asks for another; one that isn't valid isn't asked for
AppField {
    id: root
    property string value
    property bool valid: true
    signal saved(string text)
    x: 33; width: parent ? parent.width - x : 0        // level with the row's words
    function keep() { if (valid && text !== value) saved(text) }
    function leave() { const f = Frame.of(root); if (f) f.forceActiveFocus() }
    onValueChanged: if (!input.activeFocus) text = value
    Component.onCompleted: text = value
    onAccepted: if (valid) leave()
    onEscaped: { text = value; leave() }
    // What isn't valid is taken back as the field is left. Another window taking the keys isn't leaving it: what is half written waits for them
    // to come back, unsaved. Qt then takes the focus from the window's contentItem, which going to another row doesn't
    Connections {
        target: root.input
        function onActiveFocusChanged() {
            if (root.input.activeFocus || root.Window.contentItem && !root.Window.contentItem.focus) return
            root.keep()
            if (!root.valid) root.text = root.value
        }
    }
}
