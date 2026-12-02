import QtQuick
import qs
import qs.kit

// Settings' signature of the account shown (#3314): a few lines in a frame, saved into account.conf (lib/signature.py,
// which keeps the file's other lines and comments) when it is left: Esc, ⌘⏎, a click elsewhere or the panel closing.
// Mail adds the "-- " line above it when it signs, so it isn't typed here. The accounts are read again after a save,
// so the next message is signed with it without a restart. Apart from SettingsPanel.qml, which places it between the
// settings and the sorting rules and gives it the keyboard on ⏎ (edit()).
Column {
    id: root
    required property var win
    property bool current: false        // the row the panel's keys are on
    signal finished()                     // the field gave the keyboard back to the panel
    readonly property QtObject c: win.look
    // The account's signature as compose.py gives it, without the separator line it starts with
    readonly property string saved: {
        const s = win.account.signature || ""
        return s.startsWith("-- \n") ? s.slice(4) : s
    }
    property string error: ""
    property bool justSaved: false
    readonly property bool editing: area.input.activeFocus
    spacing: 10

    function edit() { area.input.forceActiveFocus(); area.input.cursorPosition = area.text.length }
    function save() {
        const id = win.account.id, t = area.text
        if (!id || t.replace(/\s+$/, "") === saved) return
        win.mailer.nightmail(["signature", id, "--set", t, "--json"], out => {
            let r
            try { r = JSON.parse(out) } catch (e) { r = { error: out.trim() || "No answer from nightmail signature" } }
            root.error = r.error || ""
            if (r.error) return
            root.justSaved = true
            savedTimer.restart()
            win.reloadAccounts()
        })
    }

    // The field follows the account (Ctrl Tab, a reload) unless it is being written in
    onSavedChanged: if (!editing) area.text = saved
    Component.onCompleted: area.text = saved
    Connections {
        target: root.win
        function onAcctChanged() { root.error = ""; area.text = root.saved }
    }
    // Leaving it any way saves: Esc, Tab, a click elsewhere, the panel closing
    Connections {
        target: area.input
        function onActiveFocusChanged() { if (!area.input.activeFocus) root.save() }
    }
    Timer { id: savedTimer; interval: 2000; onTriggered: root.justSaved = false }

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
        onSave: root.finished()
        onEscaped: root.finished()
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.error || (root.justSaved ? "Saved" :
              "Under what you write from " + win.account.address + ", after a “-- ” line Mail adds"
              + (root.editing ? ". Esc or ⌘⏎ saves" : ". ⏎ edits"))
        color: root.error ? c.danger : c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
    }
}
