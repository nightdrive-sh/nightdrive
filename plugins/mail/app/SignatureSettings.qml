import QtQuick
import qs
import qs.kit

// Settings' Signature: the signature of the account shown (#3314), a few lines in a frame, saved into account.conf (lib/signature.py, which
// keeps the file's other lines and comments) when it is left: Esc, ⌘⏎, a click elsewhere, another page or the panel closing. Mail adds the
// "-- " line above it when it signs, so it isn't typed here. The accounts are read again after a save, so the next message is signed with it
// without a restart
Column {
    id: root
    required property QtObject c
    required property var win
    signal finished()                     // the field gave the keyboard back to the panel
    signal settled()                      // no save is under way any more
    property int saving: 0
    // Saves what is written, and says whether it is on the disk. One that failed isn't tried again: Mail would never quit
    function kept() { if (error === "") save(); return saving === 0 }
    width: parent ? parent.width : 0
    spacing: 14
    // The account's signature as compose.py gives it, without the separator line it starts with
    readonly property string saved: typed(win.account)
    function typed(account) {
        const s = account.signature || ""
        return s.startsWith("-- \n") ? s.slice(4) : s
    }
    property string error: ""
    property bool justSaved: false
    readonly property bool editing: area.input.activeFocus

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
        saving++
        // On stdin ("-"): as an argument a signature of just "-" was read as "take it from stdin" and emptied it
        win.mailer.nightmail(["signature", id, "--set", "-", "--json"], out => {
            let r
            try { r = JSON.parse(out) } catch (e) { r = { error: out.trim() || "No answer from nightmail signature" } }
            answered(id, was, r)
            if (--saving === 0) settled()
        }, t)
    }
    function answered(id, was, r) {
        // Another account on show meanwhile, another page, or Settings closed: a failure is said in the toast, not
        // under the next account's field or where nobody sees it
        if (r.error && (root.forId !== id || !root.visible)) win.say("Signature of " + id + " not saved: " + r.error, { danger: true })
        if (root.forId !== id) return
        root.error = r.error || ""
        if (r.error) { root.forSaved = was; return }
        root.justSaved = true
        savedTimer.restart()
        win.reloadAccounts()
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

    AppSettingsText { c: root.c; text: "Added to the end of messages from " + root.win.account.address + "." }
    AppSettingsStop {
        c: root.c
        Column {
            // ⏎ on it goes on from the end of the text: the row's own way selects all of it, for the next key to write over
            function act() { root.edit() }
            width: parent.width
            spacing: 8
            // ↑ on the first line and ↓ on the last stay in the text: AppSettings would leave it for another row
            Keys.onUpPressed: {}
            Keys.onDownPressed: {}
            AppTextArea {
                id: area
                width: parent.width
                c: root.c
                boxHeight: 140
                input.onTextChanged: root.error = ""
                enabled: root.forId !== ""      // no account yet: what is written would be lost as it loads
                onSave: root.finished()
                onEscaped: root.finished()
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.error || (root.justSaved ? "Saved" : root.editing ? "Press Esc to save." : "Press ⏎ to edit.")
                color: root.error ? c.danger : c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
            }
        }
    }
}
