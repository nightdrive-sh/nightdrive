import QtQuick
import Quickshell.Io
import qs
import qs.kit

// The editor's photo: the contact's picture (or initials); a click on it (or Return on it, Shift+Tab from the first
// name) picks a new one, and Remove (the kit's quiet AppButton) under it takes it away. A picture is picked with the desktop's file picker (zenity,
// as Mail's attachments) and shown as it will be, its middle square; draft.newPhoto holds the choice (a file, "" to
// remove, null to keep the card's) and lib/edit.py makes it the card's photo on Save.
Column {
    id: root
    required property QtObject c
    property var draft: null
    property int size: 72
    spacing: 8

    // What the avatar shows: the picked picture, none once removed, else the card's own
    property string shown: ""
    onDraftChanged: shown = draft ? (draft.newPhoto !== null && draft.newPhoto !== undefined ? draft.newPhoto : draft.photo || "") : ""

    function set(picture) {
        // In place, as the fields edit the draft (the editor tells a change by the draft's text)
        root.draft.newPhoto = picture
        root.shown = picture
    }
    function pick() { if (!picker.running) picker.running = true }

    Process {
        id: picker
        command: ["zenity", "--file-selection", "--title=Choose a photo",
                  "--file-filter=Pictures | *.jpg *.jpeg *.png *.webp *.gif *.bmp *.tif *.tiff *.JPG *.JPEG *.PNG"]
        stdout: StdioCollector { id: picked }
        // Cancelled: nothing printed, nothing changes
        onExited: { const p = picked.text.trim(); if (p) root.set(p) }
    }

    Avatar {
        id: avatar
        anchors.horizontalCenter: parent.horizontalCenter
        c: root.c; size: root.size; pixelSize: Math.round(root.size / 3)
        activeFocusOnTab: true
        border.width: activeFocus ? 2 : 0
        border.color: root.c.primary
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter && e.key !== Qt.Key_Space) return
            root.pick()
            e.accepted = true
        }
        person: root.draft ? {
            initials: ((root.draft.given || "").charAt(0) + (root.draft.family || root.draft.company || "").charAt(0)).toUpperCase(),
            photo: root.shown
        } : {}
        HoverHandler { id: avatarHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.pick() }
        // Under the pointer (or with the focus) it says what a click does
        Rectangle {
            anchors.fill: parent
            radius: width / 2
            visible: avatarHover.hovered || avatar.activeFocus
            color: Qt.rgba(0, 0, 0, 0.6)
            Text {
                anchors.centerIn: parent
                text: Icons.g("camera"); font.family: Icons.family; font.pixelSize: 18
                color: "white"
            }
        }
    }

    // The kit's quiet button (#4967); Tab still reaches it and Return or Space presses it, its edge then in the theme colour
    AppButton {
        id: remove
        anchors.horizontalCenter: parent.horizontalCenter
        visible: root.shown !== ""
        c: root.c; quiet: true; glyph: "trash-2"; label: "Remove"
        activeFocusOnTab: visible
        border.width: activeFocus ? 1 : 0
        border.color: root.c.primary
        onClicked: root.set("")
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter && e.key !== Qt.Key_Space) return
            remove.clicked()
            e.accepted = true
        }
    }
}
