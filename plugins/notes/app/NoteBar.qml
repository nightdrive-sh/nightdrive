import QtQuick
import qs
import qs.kit

// The bar over the open note, as Mail's over a message: its buttons and nothing else, the note's title and date being
// the note's own header (NoteHeader.qml) at the top of what scrolls. Rename, Trash and Apostrophe, or with a conflict its
// two ways out; at the bar's end New (also with no note at all), or while the keyboard is in the text whether it is
// saved. There is no Edit: the note is always written in where it is (#4136). In one pane a back button to the list
// first, and the buttons centred in the room after it, as in Mail. As high as the sidebars' headers, so the line under
// it runs on under their titles and the search (AppSidebar.headerLine).
Item {
    id: root
    required property QtObject c
    property bool onePane: false
    property bool editing: false         // the keyboard in the text (or a new note still empty): the status shows
    property bool hasNote: false
    property bool conflicted: false
    property string status: ""           // NoteEditor.status
    property int margin: 40              // the note's own, so the first button stands over its text
    property bool claudeButton: false    // the robot at the window's corner, when Claude isn't beside the note
    property bool claudeAsks: false
    signal claudeAsked()
    signal back()
    signal newNote()
    signal rename()
    signal trash()
    signal apostrophe()
    signal keepTheirs()
    signal keepMine()
    height: 62
    // What the bar offers now, as Mail's actions: each a kit AppBarButton (frameless, as Mail's), its name shown while every name fits (labels)
    readonly property var actions: conflicted ? [
            { id: "mine", glyph: "save", label: "Keep mine", strong: true, tip: "Write yours over the one saved elsewhere", keys: "⌘S" },
            { id: "theirs", glyph: "rotate-ccw", label: "Keep theirs", tip: "Drop what you wrote since, take the saved one", keys: "" }
        ] : !hasNote ? [] : [
            { id: "rename", glyph: "text-cursor-input", label: "Rename", tip: "Rename", keys: "F2  r" },
            { id: "trash", glyph: "trash-2", label: "Trash", tip: "Move to the trash", keys: "d  Del" },
            { id: "apostrophe", glyph: "external-link", label: "Apostrophe", tip: "Open in Apostrophe", keys: "⇧⏎" }
        ]
    function act(id) {
        if (id === "rename") rename()
        else if (id === "trash") trash()
        else if (id === "apostrophe") apostrophe()
        else if (id === "mine") keepMine()
        else if (id === "theirs") keepTheirs()
    }
    // Names on while the buttons with their names and New's (or the saved state) fit beside each other; else glyphs
    // alone, and the tips say the rest. Measured from copies with their names, as Mail measures its bar.
    readonly property real start: onePane ? backButton.x + backButton.width + 8 : margin - 10
    readonly property real endWidth: editing ? statusText.implicitWidth : newFull.implicitWidth
    readonly property bool labels: fullRow.implicitWidth + 16 + endWidth + 14 + claudeRoom <= width - start
    readonly property real claudeRoom: claudeButton ? claude.width + 10 : 0

    // No line under it (#3977, as the other apps'). Its buttons' middle level with the sidebar's logo and the search
    readonly property real lineOffset: c.top - (c.compact ? 0 : 2) - 7 + 18 - height / 2

    Row {
        id: fullRow
        visible: false
        spacing: 2
        Repeater { model: root.actions; delegate: AppBarButton { required property var modelData; large: true; c: root.c; glyph: modelData.glyph; label: modelData.label } }
    }
    AppButton { id: newFull; visible: false; large: true; c: root.c; glyph: "plus"; label: "New note" }

    AppHeaderButton {
        id: backButton
        visible: root.onePane
        anchors.left: parent.left; anchors.leftMargin: 11; anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.lineOffset
        c: root.c; glyph: "arrow-left"; tip: "The notes"; keys: "Esc"; tipAlign: "left"
        onClicked: root.back()
    }
    Row {
        id: buttons
        // In one pane centred in the room after the back button, as in Mail
        readonly property real end: root.width - 14 - root.claudeRoom - (statusText.visible ? statusText.width : newButton.width) - 16
        x: root.onePane ? Math.max(root.start, Math.min((root.width - width) / 2, end - width)) : root.start
        anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: root.lineOffset
        spacing: 2
        Repeater {
            model: root.actions
            delegate: AppBarButton {
                required property var modelData
                large: true
                c: root.c; glyph: modelData.glyph; label: modelData.label; compact: !root.labels; strong: !!modelData.strong
                tip: modelData.tip; keys: modelData.keys
                onClicked: root.act(modelData.id)
            }
        }
    }
    readonly property real edge: onePane ? 14 : c.pad + 16
    ClaudeButton {
        id: claude
        visible: root.claudeButton
        anchors.right: parent.right; anchors.rightMargin: root.edge; anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.lineOffset
        c: root.c
        asks: root.claudeAsks
        tip: "Ask Claude about your notes"
        onClicked: root.claudeAsked()
    }
    // New note at the bar's end, as Tasks' New task (Jari, #3977): the kit's large pill button, apart from what acts on
    // the open note (it shows with no note at all, too)
    AppButton {
        id: newButton
        visible: !root.editing
        anchors.right: parent.right; anchors.rightMargin: root.edge + root.claudeRoom; anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.lineOffset; large: true
        c: root.c; glyph: "plus"; label: !root.labels && root.hasNote ? "" : "New note"
        tip: "New note"; keys: "n"; tipAlign: "right"
        onClicked: root.newNote()
    }

    // While writing, whether what is written is saved, at the bar's end
    Text {
        id: statusText
        visible: root.editing
        anchors.right: parent.right; anchors.rightMargin: root.claudeButton ? root.edge + root.claudeRoom + 4 : 20; anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: root.lineOffset
        textFormat: Text.PlainText
        text: root.status
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.conflicted ? root.c.danger : root.c.faint
    }
}
