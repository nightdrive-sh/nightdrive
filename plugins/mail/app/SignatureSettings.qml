import QtQuick
import qs
import qs.kit

// Settings' signature of the account shown (#3314): a few lines in a frame, saved into account.conf (lib/signature.py,
// which keeps the file's other lines and comments) when it is left: Esc, ⌘⏎, a click elsewhere or the panel closing.
// Mail adds the "-- " line above it when it signs, so it isn't typed here. The accounts are read again after a save,
// so the next message is signed with it without a restart. Apart from SettingsPanel.qml, which places it between the
// settings and the sorting rules and gives it the keyboard on ⏎ (edit()). On the kit's row ground as the settings above
// it, lit where the keys are, with Edit (⏎) as the kit's button with its key as a cap (#4968).
Rectangle {
    id: root
    required property var win
    property bool current: false        // the row the panel's keys are on
    signal finished()                     // the field gave the keyboard back to the panel
    readonly property QtObject c: win.look
    // The account's signature as compose.py gives it, without the separator line it starts with
    readonly property string saved: typed(win.account)
    function typed(account) {
        const s = account.signature || ""
        return s.startsWith("-- \n") ? s.slice(4) : s
    }
    property string error: ""
    property bool justSaved: false
    readonly property bool editing: area.input.activeFocus
    height: body.implicitHeight + 20
    radius: c.radius
    color: c.rowFill(false, current || editing, false, false)
    border.color: c.rowLine(false, current || editing, false, true)
    border.width: c.rowFramed(current || editing, true) ? 2 : 1

    // The account the field's text is of, and its signature as loaded: another account (a notification's message
    // opened) while it is being written saves it to the account it was written for, not over the next one's, and
    // before the field shows the next one's
    property string forId: ""
    property string forSaved: ""
    // From win.account itself: on a change of account the binding of saved may still be the last one's
    function load() { forId = win.account.id; forSaved = typed(win.account); area.text = forSaved }

    function edit() { if (!forId) return; area.input.forceActiveFocus(); area.input.cursorPosition = area.text.length }
    function save() {
        const id = forId, t = area.text, was = forSaved
        if (!id || t.replace(/\s+$/, "") === forSaved) return
        forSaved = t.replace(/\s+$/, "")      // not saved twice as the focus moves on; back if it fails
        // On stdin ("-"): as an argument a signature of just "-" was read as "take it from stdin" and emptied it
        win.mailer.nightmail(["signature", id, "--set", "-", "--json"], out => {
            let r
            try { r = JSON.parse(out) } catch (e) { r = { error: out.trim() || "No answer from nightmail signature" } }
            // An account switched away from meanwhile: its failure is said in the toast, not under the
            // next account's field
            if (root.forId !== id) { if (r.error) win.say("Signature of " + id + " not saved: " + r.error, { danger: true }); return }
            root.error = r.error || ""
            if (r.error) { root.forSaved = was; return }
            root.justSaved = true
            savedTimer.restart()
            win.reloadAccounts()
        }, t)
    }

    // The field follows the account's (a reload) unless it is being written in
    onSavedChanged: if (!editing && forId === win.account.id) load()
    Component.onCompleted: load()
    // Another account on show, by its id: the panel is made before the accounts are read, and the first of them keeps
    // acct at 0, so the field stayed empty and what was written in it was no account's to save (#6267)
    Connections {
        target: root.win
        function onAccountChanged() {
            if (root.forId === root.win.account.id) return
            root.save(); root.error = ""; root.load()
        }
    }
    // Leaving it any way saves: Esc, Tab, a click elsewhere, the panel closing
    Connections {
        target: area.input
        function onActiveFocusChanged() { if (!area.input.activeFocus) root.save() }
    }
    Timer { id: savedTimer; interval: 2000; onTriggered: root.justSaved = false }

    Column {
        id: body
        x: 12; y: 10; width: parent.width - 24
        spacing: 10
        Text {
            width: parent.width; elide: Text.ElideRight
            text: "Signature"
            color: root.current || root.editing ? c.title : c.text; font.family: c.font; font.pixelSize: Theme.size.body
        }
        AppTextArea {
            id: area
            width: parent.width
            c: root.c
            boxHeight: 96
            enabled: root.forId !== ""      // no account yet: what is written would be lost as it loads
            onSave: root.finished()
            onEscaped: root.finished()
        }
        Text {
            width: parent.width; wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.error || (root.justSaved ? "Saved" :
                  "Under what you write from " + win.account.address + ", after a “-- ” line Mail adds"
                  + (root.editing ? ". Esc or ⌘⏎ saves" : ""))
            color: root.error ? c.danger : c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        }
        AppButton {
            visible: !root.editing
            c: root.c
            glyph: "pencil"; label: "Edit"; cap: "⏎"; tipAlign: "left"
            onClicked: root.edit()
        }
    }
}
