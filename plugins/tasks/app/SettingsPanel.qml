import QtQuick
import qs
import qs.kit

// Tasks' settings (⌘,, the sidebar's gear, `tasks settings`). Ask's questions were here (#3930) and moved to the Ask
// menu's own Edit… (AskEdit, #3980); the panel stays, with the way there, for the general settings Tasks will get
// (Jari 30.11.: keep ⌘,).
AppPanel {
    id: root
    signal closed()
    signal editAsk()            // the way to the Ask menu's rows
    visible: false
    cardWidth: Math.min(520, parent ? parent.width - 32 : 520)
    spacing: 14

    function open() { visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape || (e.key === Qt.Key_Comma && ctrl)) close()
        else return
        e.accepted = true
    }

    Text { width: parent.width; text: "Settings"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: "Nothing to set here yet. The Ask menu's rows (Create plan and the questions) are edited from Edit… at its foot."
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    AppButton {
        c: root.c; large: true; quiet: true; glyph: "pencil"; label: "Edit the Ask menu"; tipAlign: "left"
        onClicked: { root.visible = false; root.editAsk() }
    }
    // Close as the kit's answers are (#4970), its Esc a cap, rather than an esc cap alone in the header
    AppButton {
        c: root.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: root.close()
    }
}
