import QtQuick
import qs
import qs.kit

// A name asked for in a panel (Garage: a snapshot's, or a VM's to delete it; Tasks: a new task's title): the question
// as a heading over a big field with its text picked, so typing replaces it, and a hint line under it when there is
// something to say. Tasks' (#3885): the card up where the eye is, not in the middle. Return answers, Esc or a click
// outside doesn't. ask(title, initial, then, pickTo, hint) opens it; then gets the trimmed text, and closed comes out
// either way, for the app to take the focus back. pickTo picks only the text's start up to there (a file's name without
// its ".pdf", as Files' rename does); -1 or none picks it all.
//
// A second answer (Tasks' New task: Add and do, #3922): altLabel, set as the panel is made, names it beside the first;
// alt(text) gets the text on Shift+Return or that button instead of then. The field is one line, so Shift+Return is
// free. A third (Tasks' Add and open, #4100): thirdLabel the same way, third(text) on Ctrl+Shift+Return or its button;
// only beside altLabel (⌘⇧Return is the desktop's browser, so it is the real Ctrl). Without altLabel, okLabel's button
// shows with Cancel (Tasks' Save of a folder or a name, #3946), as AppConfirm's. Every prompt shows its answers and their
// keys since #4962, OK unless okLabel names another (a rename's, a new folder's); buttons, which asked for them before,
// is kept for its callers.
//
// In the kit's current style (#4959, as Files' Print panel, #4927): the panel's own radius, its padding 32, the field framed as
// AppField's, and the answers the kit's large pill AppButtons with their keys as caps (⏎, ⇧⏎, Ctrl⇧⏎, Esc).
//
// paste, a function(field, e) set by the app, sees ⌘V first and returns true when it took it (Tasks' New task keeps a
// pasted picture with the task, #3937); without it, or when it returns false, the field pastes as before. While hold is
// true (that paste still on its way, #5094) an answer waits for it, so a quick ⌘V ⏎ has what was pasted; Esc doesn't.
AppPanel {
    id: root
    property var done: null
    property var alt: null
    property var third: null
    property string title: ""
    property string hint: ""
    property string okLabel: "OK"
    property string altLabel: ""
    property string thirdLabel: ""
    property bool buttons: false
    property var paste: null
    property bool hold: false
    property var held: null                  // the answer waiting: answer()'s second and which
    // Later: an AppCli is no longer busy a moment before its caller has the result
    onHoldChanged: if (!hold) Qt.callLater(answerHeld)
    function answerHeld() { if (held && !hold) answer(true, held.second, held.which) }
    readonly property alias input: field
    visible: done !== null
    cardWidth: Math.min(560, width - 80)     // Tasks': 40 px from a narrow window's sides
    cardTop: 0.22
    // Jari 10.12. (#4959): more room above and below than AppPanel's short-window 18, a little less at the sides than 40,
    // and the answers a step apart from the rest
    padX: width < 480 ? 20 : 32
    padY: 32
    footerGap: 10
    spacing: 14
    onOutsideTapped: answer(false)

    function ask(title, initial, then, pickTo, hint, alt, third) {
        root.alt = alt || null
        root.third = third || null
        held = null
        root.title = title
        root.hint = hint || ""
        field.text = initial || ""
        done = then
        field.forceActiveFocus()
        if (pickTo !== undefined && pickTo >= 0) field.select(0, pickTo)
        else field.selectAll()
    }
    signal closed()
    // second: the alt answer (Shift+Return), when the panel has one; which: "third" for the third (Ctrl+Shift+Return)
    function answer(ok, second, which) {
        if (ok && hold) { held = { second: second, which: which }; return }
        held = null
        // no alt or third given: their keys answer as Return
        const d = which === "third" && third ? third : second && alt ? alt : done
        done = null
        alt = null
        third = null
        if (ok && d) d(field.text.trim())
        closed()
    }

    Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: root.title
        font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        color: root.c.title
    }
    Rectangle {
        width: parent.width
        height: 40
        radius: 8
        color: "transparent"
        border.color: field.activeFocus ? root.c.primary : root.c.line
        TextInput {
            id: field
            anchors.fill: parent
            anchors.leftMargin: 12; anchors.rightMargin: 12
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            selectByMouse: true
            font.family: root.c.font; font.pixelSize: Theme.size.lead
            color: root.c.title
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            Keys.onPressed: e => {
                if (TextKeys.key(e, field)) return
                if (root.paste && root.paste(field, e)) { e.accepted = true; return }
                if (e.key === Qt.Key_Escape) root.answer(false)
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                    // Held since before the question came: the press that opened it doesn't answer it too (#4599)
                    if (e.isAutoRepeat) { e.accepted = true; return }
                    const shift = (e.modifiers & Qt.ShiftModifier) !== 0
                    root.answer(true, shift, shift && (e.modifiers & Qt.ControlModifier) ? "third" : "")
                }
                else return
                e.accepted = true
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: root.hint !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        text: root.hint
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.c.dim
    }
    // The answers: the strong one is Return's. A Flow, so a narrow card puts the second under it. Always shown
    // (#4962): AppPanel lifts this into its footer, and buttons shown there only later stayed blank (#3922).
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; label: root.okLabel; cap: "⏎"; onClicked: root.answer(true, false) }
        AppButton { c: root.c; large: true; panelAnswer: true; visible: root.altLabel !== ""; label: root.altLabel; cap: "⇧⏎"; onClicked: root.answer(true, true) }
        AppButton { c: root.c; large: true; panelAnswer: true; visible: root.altLabel !== "" && root.thirdLabel !== ""; label: root.thirdLabel; cap: "Ctrl⇧⏎"; onClicked: root.answer(true, true, "third") }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; visible: root.altLabel === ""; label: "Cancel"; cap: "Esc"; onClicked: root.answer(false) }
    }
}
