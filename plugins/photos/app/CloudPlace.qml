import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords

// Settings, before Photos Cloud is set up: a Storage Box step by step (StorageBoxPanel), or a remote rclone has already
Column {
    id: root
    required property QtObject c
    required property var cloud             // Cloud.qml
    signal boxAsked()
    signal escaped()
    spacing: 16
    property var places: null               // `photos cloud remotes`
    property string wrong: ""
    property bool busy: false
    readonly property var remotes: places ? places.remotes || [] : []
    readonly property bool ready: !!places && places.rclone
    function look() {
        wrong = ""
        cloud.run(["remotes"], got => {
            if (got.error) { wrong = got.error.text; return }
            places = got
            if (!remotes.some(r => r.name === remote.picked)) remote.picked = remotes.length ? remotes[0].name : ""
        })
    }
    function key(e) { if (e.text !== "b" || !ready) return false; boxAsked(); return true }
    readonly property string spec: remote.picked ? remote.picked + ":" + folder.text.trim().replace(/^\/+|\/+$/g, "") : ""
    function use() {
        if (!spec || busy) return
        busy = true
        wrong = ""
        cloud.setUp(spec, why => { busy = false; wrong = why })
    }

    component Said: Text {
        width: root.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
    }
    Said { text: "Keep a copy of all your photos in a place of your own: a Storage Box, S3 or Google Drive. New photos are uploaded there automatically, and each file is checked after it is uploaded. Nothing is removed from this computer unless you turn that on. If another computer’s library is already there, this computer only looks at it." }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.places && !root.places.rclone ? "Photos Cloud needs rclone: sudo dnf install rclone" : root.wrong }
    AppButton {
        visible: root.ready
        c: root.c; large: true; strong: !root.remotes.length
        glyph: "server"; label: "Set Up a Storage Box…"; cap: "b"
        onClicked: root.boxAsked()
    }
    Said { visible: root.ready && !root.remotes.length; font.pixelSize: Theme.size.small; text: "To use another place, add it with rclone config in a terminal. It is then listed here." }
    Rectangle { visible: root.remotes.length > 0; width: parent.width; height: 1; color: root.c.divider }
    AppSelect {
        id: remote
        z: 1
        visible: root.remotes.length > 0
        width: parent.width
        c: root.c
        label: "Or use a place you have in rclone"
        options: root.remotes.map(r => ({ id: r.name, name: r.name, detail: CloudWords.KINDS[r.type] || r.type }))
        onAccepted: root.use()
        onEscaped: root.escaped()
    }
    AppField {
        id: folder
        visible: root.remotes.length > 0
        width: parent.width
        c: root.c
        label: "Folder there"
        hint: "it is made if it isn’t there"
        text: "Photos"
        onAccepted: root.use()
        onEscaped: root.escaped()
    }
    AppButton {
        visible: root.remotes.length > 0
        c: root.c; large: true; strong: true
        enabled: root.spec !== "" && !root.busy
        busy: root.busy
        glyph: root.busy ? "loader-circle" : "cloud-upload"; label: root.busy ? "Setting up…" : "Use " + root.spec; maxWidth: root.width
        onClicked: root.use()
    }
}
