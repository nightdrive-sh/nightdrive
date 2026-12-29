import QtQuick
import qs
import qs.kit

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
    readonly property string kinds: "sftp: SFTP, s3: S3, drive: Google Drive, onedrive: OneDrive, dropbox: Dropbox, webdav: WebDAV, b2: Backblaze B2, crypt: encrypted, local: this computer"
    function kind(type) { const m = kinds.split(", ").find(k => k.startsWith(type + ": ")); return m ? m.slice(type.length + 2) : type }

    function look() {
        wrong = ""
        cloud.run(["remotes"], got => {
            if (got.error) { wrong = got.error.text; return }
            places = got
            if (!remotes.some(r => r.name === remote.picked)) remote.picked = remotes.length ? remotes[0].name : ""
        })
    }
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
    Said { text: "Your whole library in a place of your own as well: a Storage Box, S3, Google Drive. New photos are uploaded there by themselves, and each is read back to be sure that it came whole. Nothing leaves this computer unless you turn that on. Where another computer’s library is already, this one only looks at it." }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.places && !root.places.rclone ? "Photos Cloud needs rclone: sudo dnf install rclone" : root.wrong }
    AppButton {
        visible: root.ready
        c: root.c; large: true; strong: !root.remotes.length
        glyph: "server"; label: "Set Up a Storage Box…"; cap: "b"
        onClicked: root.boxAsked()
    }
    Said { visible: root.ready && !root.remotes.length; font.pixelSize: Theme.size.small; text: "For another place, make it with rclone config in a terminal, and it is listed here." }
    Rectangle { visible: root.remotes.length > 0; width: parent.width; height: 1; color: root.c.divider }
    AppSelect {
        id: remote
        z: 1
        visible: root.remotes.length > 0
        width: parent.width
        c: root.c
        label: "Or a place rclone has"
        options: root.remotes.map(r => ({ id: r.name, name: r.name, detail: root.kind(r.type) }))
        onAccepted: root.use()
        onEscaped: root.escaped()
    }
    AppField {
        id: folder
        visible: root.remotes.length > 0
        width: parent.width
        c: root.c
        label: "Folder there"
        hint: "made if there is none"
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
