import QtQuick
import qs
import qs.kit

// A template filled in (#4586): the model on the bed, the page's whole width, and under it a bar with Print, Add to the
// library and Settings (TemplateBar, #4848). Settings floats its fields over the bed (TemplateForm), which follows as they
// are typed. ⏎ prints it: it goes to the library as any print, and Forge asks about the bed. Opened from a print made
// from a template, its fields are that print's, open at once, and ⏎ saves them.
Item {
    id: page
    required property QtObject c
    required property var store
    required property var form              // Form.qml
    property bool working: false            // Claude is at it (TemplateDesk)
    property bool asks: false               // it waits for an answer
    property bool claudeButton: false        // the button that brings Claude beside it
    property var preview: null              // Preview: the model alone, full screen (f)
    signal toClaude()
    signal back()
    signal leave()                          // the settings closed: the keys back to the window
    signal done(var p, bool printIt)        // the print as the library has it now
    readonly property var t: form.template
    readonly property bool editing: form.printId !== ""
    readonly property bool canPrint: !editing && !store.printing
    readonly property bool empty: !t || t.fields.length === 0       // being designed: no model yet, and no fields
    readonly property bool ready: !empty && !form.saving && form.error === ""

    readonly property alias settingsOpen: settings.visible
    // The settings' card, at its first field: a print's fields to change, e, ↓ or Settings on the page
    // Nothing to set while it is being designed: no card then
    function focusFirst() { if (!empty) settings.open(0) }
    function openSettings() { if (settings.visible) settings.close(); else focusFirst() }
    function closeSettings() { settings.close() }
    // A card left open would greet the next visit without the keys, and Esc there would leave the page
    onVisibleChanged: if (!visible) settings.hide()
    function lookAgain() { stage.reset() }
    function enlarge() { stage.enlarge() }
    function save(printIt) { if (ready) form.save(d => page.done(d, printIt)) }
    function go() { save(canPrint) }

    AppPageHeader {
        id: head
        x: backButton.room; width: parent.width - x      // the back arrow before it has room of its own (PageBack)
        c: page.c
        title: page.t ? page.t.name : "Your own model"
        subtitle: page.form.made ? page.form.made.size.map(n => Math.round(n)).join(" × ") + " mm" : " "
        AppIconButton {
            c: page.c; visible: page.claudeButton
            glyph: "sparkles"; glyphSize: 16; tip: page.t && page.t.own ? "Change it with Claude" : "Change a copy with Claude"; keys: "⌘J"; tipAlign: "right"
            onClicked: page.toClaude()
        }
    }
    PageBack { id: backButton; c: page.c; head: head; keys: "Esc"; onClicked: page.back() }

    Stage {
        id: stage
        // With the settings open, the room they leave: beside them in a wide page, above them in a narrow one
        readonly property bool beside: settings.visible && page.width >= 620
        readonly property bool above: settings.visible && page.width < 620
        anchors.left: parent.left; anchors.right: beside ? settings.left : parent.right
        anchors.top: head.bottom; anchors.topMargin: 12
        anchors.bottom: page.empty ? parent.bottom : above ? settings.top : bar.top
        c: page.c
        steady: true
        preview: page.preview
        mesh: page.form.made ? page.form.made.mesh : ""
        size: page.form.made ? page.form.made.size : [0, 0, 0]
        layout: page.form.made ? page.form.made.layout : null
        opacity: page.form.error ? 0.35 : 1             // the model is of the fields before
    }
    // Another template is looked at from the start, its settings closed; the same one changed by Claude from where it was
    readonly property string of: t ? t.id + " " + form.printId : ""
    onOfChanged: { stage.reset(); settings.close() }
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
    // What the bed shows now, at its foot: the model being made, Claude at it, or a value that was refused
    Text {
        visible: !page.empty && text !== ""
        x: head.x + head.indent; width: parent.width - x - head.indent
        anchors.bottom: bar.top; anchors.bottomMargin: 12
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: page.form.error || (page.form.made ? (page.working ? "Claude is at it: this is the one before" : "") : "Making the model…")
        font.family: page.c.font; font.pixelSize: Theme.size.small
        color: page.form.error ? page.c.danger : page.c.dim
    }

    TemplateBar {
        id: bar
        visible: !page.empty
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: implicitHeight
        c: page.c
        page: page
        onSettings: page.openSettings()
    }
    // Floating over the bed above the bar, at its right where Settings is: the model stays in sight beside it in a wide
    // page, above it in a narrow one
    TemplateForm {
        id: settings
        readonly property int margin: 14
        width: Math.min(400, parent.width - 2 * margin)
        x: parent.width - width - margin
        // A narrow page keeps some of the bed above it, which gives way first in a short window
        readonly property real room: bar.y - margin - stage.y
        height: Math.max(0, Math.min(fullHeight, page.width < 620 ? Math.max(room - 170, Math.min(room, 200)) : room))
        y: bar.y - margin - height
        z: 2
        c: page.c
        page: page
        form: page.form
        onClosed: page.leave()
    }
}
