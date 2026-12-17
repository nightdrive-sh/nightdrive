import QtQuick
import qs
import qs.kit

// A yes-or-no question before what can't be undone (Garage: deleting or restoring a snapshot): the question, a line on
// what it means, and the button that does it (action). Return answers yes, Esc or a click outside no; the app shows and
// hides it (visible) and acts on answered. other is a second way to do it beside the action (Files: Run in Terminal),
// on Ctrl+Return (⌘⏎), answered by otherChosen; none when it is empty, as most questions have.
// In the kit's current style (#4962, as Files' Print panel, #4927): a demibold heading, and the answers the kit's large
// pill AppButtons, their keys as caps (⏎, Ctrl⏎, Esc), the action strong and with its glyph.
AppPanel {
    id: root
    property string question
    property string detail
    property string action: "Delete"
    property string glyph: "trash-2"      // what the action is, shown on its button (Run's play, Replace's replace)
    property string other: ""
    signal answered(bool ok)
    signal otherChosen()
    cardWidth: 440
    onOutsideTapped: answered(false)
    onVisibleChanged: if (visible) forceActiveFocus()
    function yes(e) {
        if (e.isAutoRepeat) return      // held since before the question came: not an answer to it (#4599)
        if (other !== "" && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) otherChosen()
        else answered(true)
    }
    Keys.onReturnPressed: e => yes(e)
    Keys.onEnterPressed: e => yes(e)
    Keys.onEscapePressed: answered(false)

    // Plain text: a question may quote what others wrote (an event's title from an invitation), and rich text would
    // style it or load an image it names
    Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: root.question
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }
    Text {
        visible: root.detail !== ""
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        text: root.detail
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    // A Flow, not a Row: three answers outgrow a narrow window's card, and the last goes under the others
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: root.glyph; label: root.action; cap: "⏎"; onClicked: root.answered(true) }
        AppButton { c: root.c; large: true; panelAnswer: true; visible: root.other !== ""; label: root.other; cap: "Ctrl⏎"; onClicked: root.otherChosen() }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.answered(false) }
    }
}
