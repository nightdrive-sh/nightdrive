import QtQuick
import qs

// A labelled one-line text field in a frame, for the panels (Garage: a new VM's name, its ISO, a snapshot's name).
// Return comes out as accepted and goes no further, Esc as escaped (the panel closes). Typing into one that is read-only comes out as
// refused, so the panel can say why rather than the keys doing nothing. A part built on it (AppDatePicker) sees each key
// first through keyFilter, a function(event) that accepts what it takes, and keeps endRoom free at the frame's right.
// cap shows the panel's key to the field as the kit's KeyCap after the label (Recorder's Folder, f: #4973).
// large is the kit's current panel size, AppPrompt's (#4959): a 40 px frame, the label and the text a step bigger, for
// a field that is the card's one question (Chat's name card, #5209); ground fills the frame, so one on a raised card
// shows as a field rather than a faint edge.
Column {
    id: root
    required property QtObject c
    property string label
    property string hint: ""            // after the label, smaller and grey: what goes in ("GB", "1 to 8")
    property string cap: ""             // the key that takes the panel to the field ("f"), a cap after the label; "": none
    property bool large: false
    property color ground: "transparent"
    property alias text: input.text
    property alias input: input
    property var keyFilter: null        // function(e): sees each key before the field; e.accepted = true takes it
    property int endRoom: 0             // room at the frame's right for a part's own glyph
    readonly property Item frame: box   // the framed box, under the label: where a popup hangs from
    signal accepted()
    signal escaped()
    signal refused()
    spacing: 6
    // No label and no hint: the field alone, its label beside it in the caller's own row (Files' Save bar, #4963)
    Row {
        visible: root.label !== "" || root.hint !== "" || root.cap !== ""
        spacing: 8
        Text { id: title; textFormat: Text.PlainText; text: root.label; color: root.c.title; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.text : Theme.size.body }
        Text {
            visible: root.hint !== ""
            anchors.baseline: title.baseline
            textFormat: Text.PlainText      // a template's own words, in Forge: no tags of somebody else's
            text: root.hint; color: root.c.dim; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.small : Theme.size.caption
        }
        KeyCap { visible: root.cap !== ""; anchors.verticalCenter: title.verticalCenter; c: root.c; keys: root.cap; capSize: 18 }
    }
    Rectangle {
        id: box
        width: root.width; height: root.large ? 40 : 32; radius: root.large ? 8 : 7
        color: root.ground
        border.color: input.activeFocus ? root.c.primary : root.c.line
        TextInput {
            id: input
            anchors.fill: parent; anchors.leftMargin: root.large ? 12 : 10; anchors.rightMargin: (root.large ? 12 : 10) + root.endRoom
            verticalAlignment: TextInput.AlignVCenter
            color: root.c.text; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.text : Theme.size.body
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText; selectByMouse: true
            activeFocusOnTab: true
            clip: true
            onAccepted: root.accepted()
            // Esc here rather than in Keys.onEscapePressed, which Qt calls before onPressed: the filter would never see it
            Keys.onPressed: e => {
                if (root.keyFilter) { e.accepted = false; root.keyFilter(e); if (e.accepted) return }
                if (e.key === Qt.Key_Escape) { root.escaped(); e.accepted = true; return }
                // Qt's TextInput leaves Return unaccepted after its signals, so it went on to the window: a panel that closed
                // on accepted no longer stood in the way, and the same press did what ⏎ does there (Tasks' time started
                // Do task, #4599). Its signals are sent from here instead, and a held key's repeats do nothing.
                if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                    e.accepted = true
                    if (e.isAutoRepeat) return
                    Qt.inputMethod.commit()
                    if (input.acceptableInput) { input.accepted(); input.editingFinished() }
                    return
                }
                if (TextKeys.key(e, input)) return
                if (readOnly && (e.key === Qt.Key_Backspace || e.key === Qt.Key_Delete || (e.text.length && e.text.charCodeAt(0) >= 32)))
                    root.refused()
                e.accepted = false
            }
        }
    }
}
