import QtQuick
import qs
import qs.kit

// Tasks' settings (⌘,, the sidebar's gear, `tasks settings`), one page of the kit's AppSettings. Its one row leads to the Ask menu's own
// Edit… (AskEdit, #3980), where what Ask offers is changed.
AppSettings {
    id: root
    signal closed()
    signal editAsk()            // the way to the Ask menu's rows
    visible: false

    function open() { visible = true }
    function close() { visible = false; closed() }
    onCloseAsked: close()

    AppSettingsSection {
        c: root.c
        AppSettingsRow {
            c: root.c
            glyph: "message-circle-question"; title: "Ask menu"
            note: "Choose what Ask offers on a task."
            AppButton { c: root.c; glyph: "pencil"; label: "Edit"; onClicked: { root.visible = false; root.editAsk() } }
        }
    }
}
