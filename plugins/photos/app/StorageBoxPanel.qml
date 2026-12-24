import QtQuick
import Quickshell
import qs
import qs.kit

// A Hetzner Storage Box for Photos Cloud in three steps: what to turn on in Hetzner Console, its user name and password, which are
// tried at once, and the folder. The remote is made by `photos cloud storage-box`; the password goes there on stdin and nowhere else
AppPanel {
    id: root
    required property var cloud             // Cloud.qml
    signal closed()
    signal settled()                        // set up, and the first upload on its way
    visible: false
    cardWidth: 540
    spacing: 18
    property int step: 1
    property bool busy: false
    property string wrong: ""
    property string remote: ""              // the box's, once it has answered

    function open() { step = 1; wrong = ""; remote = ""; busy = false; password.text = ""; visible = true; forceActiveFocus() }
    function close() { password.text = ""; visible = false; closed() }
    function to(n) {
        step = n
        wrong = ""
        if (n === 1) forceActiveFocus()
        else { const f = n === 3 ? folder : user.text ? password : user; f.input.forceActiveFocus(); f.input.selectAll() }
    }
    function back() { if (busy) return; if (step === 1) close(); else to(step === 3 ? 2 : 1) }
    function next() {
        if (busy) return
        if (step === 1) { to(2); return }
        wrong = ""
        if (step === 2) {
            if (!user.text.trim()) { user.input.forceActiveFocus(); return }
            if (!password.text) { password.input.forceActiveFocus(); return }
            busy = true
            cloud.run(["storage-box", "--", user.text.trim()], got => {
                busy = false
                if (!visible) return
                if (got.error) { wrong = got.error.text; return }
                password.text = ""
                remote = got.remote
                to(3)
            }, password.text + "\n")
            return
        }
        busy = true
        cloud.setUp(remote + folder.text.trim().replace(/^\/+|\/+$/g, ""), why => { busy = false; wrong = why; if (!why) { visible = false; settled() } })
    }
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape) back()
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (!e.isAutoRepeat) next() }
        else return
        e.accepted = true
    }

    component Said: Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.15
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
    }
    Column {
        width: parent.width
        spacing: 4
        Said { text: root.step === 1 ? "Open the box to this computer" : root.step === 2 ? "Sign in to it" : "The box answers"; color: root.c.title; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
        Said { text: "Storage Box, step " + root.step + " of 3"; color: root.c.dim; font.pixelSize: Theme.size.small }
    }

    Column {
        visible: root.step === 1
        width: parent.width
        spacing: 12
        Said { text: "In Hetzner Console, open your Storage Box and choose Change settings. Turn on SSH Support and External Reachability." }
        Said { text: "Best is a sub-account for the photos alone, with a folder of its own: what this computer then has the password of reaches nothing else in the box. Turn the same two on for it." }
        AppButton { c: root.c; glyph: "external-link"; label: "Open Hetzner Console"; onClicked: Quickshell.execDetached(["xdg-open", "https://console.hetzner.com/"]) }
    }
    Column {
        visible: root.step === 2
        width: parent.width
        spacing: 14
        AppField { id: user; width: parent.width; c: root.c; label: "User name"; hint: "u123456, or u123456-sub1"; onAccepted: password.input.forceActiveFocus(); onEscaped: root.back() }
        AppField { id: password; width: parent.width; c: root.c; label: "Password"; input.echoMode: TextInput.Password; onAccepted: root.next(); onEscaped: root.back() }
        Said { text: "The password is kept in rclone’s settings on this computer (~/.config/rclone/rclone.conf), which only you can read. The box’s key is checked before it is sent."; color: root.c.dim; font.pixelSize: Theme.size.small }
    }
    Column {
        visible: root.step === 3
        width: parent.width
        spacing: 14
        AppField { id: folder; width: parent.width; c: root.c; label: "Folder for the photos in it"; hint: "made if there is none"; text: "Photos"; onAccepted: root.next(); onEscaped: root.back() }
        Said { text: "The first upload begins at once and goes on in the background, also when Photos is closed. For a big library it may take days. Nothing is removed from this computer. If another computer’s library is in that folder, this one only looks at it."; color: root.c.dim; font.pixelSize: Theme.size.small }
    }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.wrong }
    Row {
        anchors.right: parent.right
        spacing: 8
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: root.step === 1 ? "Cancel" : "Back"; cap: "Esc"; onClicked: root.back() }
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            enabled: !root.busy; busy: root.busy
            glyph: root.busy ? "loader-circle" : root.step === 3 ? "cloud-upload" : ""
            label: root.busy ? (root.step === 2 ? "Trying…" : "Setting up…") : root.step === 1 ? "Next" : root.step === 2 ? "Connect" : "Start Uploading"; cap: "⏎"
            onClicked: root.next()
        }
    }
}
