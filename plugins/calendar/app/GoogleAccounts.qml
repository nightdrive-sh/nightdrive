import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Settings' Google accounts (#4081): each [google NAME] of calendars.conf with its address and whether it is signed in,
// Sign in again and Remove, and Add Google account under them. The state is `calendar google --json` at once (the
// keyring's), then `--check` (Google's answer to a refresh: a token Google signed out is "expired"). The keys are
// SettingsPanel's: current is the keyboard's row here (accounts.length: Add), ⏎ signs in again or adds, ⌫ removes.
// Each account and Add sit on the kit's row ground, as the settings above them, so the keys' row shows (#4966).
Column {
    id: root
    required property QtObject c
    required property var app
    required property QtObject signIn       // GoogleSignIn, shared with the Add panel
    property var accounts: []
    property int current: -1                // -1: the keyboard is among the reminders' rows
    readonly property int count: accounts.length + 1
    signal addAsked()
    signal removeAsked(var account)
    signal picked(int i)                    // a click: the keyboard's row goes there
    spacing: 10

    function load() { quick.running = true }
    function activate() {
        if (current >= 0 && current < accounts.length) signInAgain(accounts[current])
        else if (current === accounts.length) addAsked()
    }
    function remove() { if (current >= 0 && current < accounts.length) removeAsked(accounts[current]) }
    function signInAgain(a) { signIn.start(a.name, []) }
    function parse(text) { try { accounts = JSON.parse(text) } catch (e) {} }
    // What the state means, and its colour
    function said(a) {
        if (signIn.name === a.name)
            return signIn.phase === "sync" ? "Signed in, syncing…" : signIn.phase === "signed" ? "Signed in"
                 : "Sign in as " + a.address + " in the browser…"
        const cals = a.calendars === 1 ? "1 calendar" : a.calendars + " calendars"
        return a.state === "signed_in" ? "Signed in · " + cals + (a.off ? " · off" : "")
             : a.state === "expired" ? "Google signed you out: sign in again"
             : a.state === "unknown" ? "Signed in · Google didn't answer" + (a.problem ? " (" + a.problem + ")" : "")
             : "Not signed in"
    }
    function tint(a) {
        return signIn.name === a.name ? c.dim : a.state === "signed_in" ? c.ok
             : a.state === "unknown" ? c.warning : c.danger
    }

    Process {
        id: quick
        command: [root.app.command, "google", "--json"]
        stdout: StdioCollector { onStreamFinished: { root.parse(text); if (root.accounts.length) check.running = true } }
    }
    Process {
        id: check
        command: [root.app.command, "google", "--check", "--json"]
        stdout: StdioCollector { onStreamFinished: root.parse(text) }
    }
    Connections {
        target: root.signIn
        function onFinished() { root.load() }
    }

    Text { text: "Google accounts"; color: root.current >= 0 ? root.c.title : root.c.text
           font.family: root.c.font; font.pixelSize: Theme.size.body }
    Repeater {
        model: root.accounts
        delegate: Rectangle {
            id: acct
            required property var modelData
            required property int index
            readonly property bool busy: root.signIn.name === modelData.name
            readonly property bool here: root.current === index
            width: root.width
            height: info.implicitHeight + 20
            radius: root.c.radius
            color: root.c.rowFill(false, here, false, false)
            border.color: root.c.rowLine(false, here, false, true)
            border.width: root.c.rowFramed(here, true) ? 2 : 1
            Column {
                id: info
                anchors { left: parent.left; right: buttons.left; leftMargin: 12; rightMargin: 8; verticalCenter: parent.verticalCenter }
                spacing: 3
                Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                       text: acct.modelData.address + "  "
                       color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.small
                       Text { x: parent.contentWidth; text: acct.modelData.name; color: root.c.faint
                              font.family: root.c.font; font.pixelSize: Theme.size.caption; anchors.baseline: parent.baseline } }
                Row {
                    spacing: 6
                    Rectangle { width: 7; height: 7; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: root.tint(acct.modelData) }
                    Text { text: root.said(acct.modelData); color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption }
                }
            }
            Row {
                id: buttons
                anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                spacing: 6
                AppButton { c: root.c; visible: acct.busy && root.signIn.url !== ""; quiet: true; glyph: "external-link"
                            label: "Open again"; onClicked: root.signIn.openAgain() }
                AppButton { c: root.c; visible: acct.busy; label: "Cancel"; onClicked: root.signIn.cancel() }
                AppButton { c: root.c; visible: !acct.busy; glyph: "log-in"; label: "Sign in again"
                            strong: acct.modelData.state === "expired" || acct.modelData.state === "signed_out"
                            busy: root.signIn.busy; onClicked: { root.picked(acct.index); root.signInAgain(acct.modelData) } }
                AppButton { c: root.c; visible: !acct.busy; quiet: true; glyph: "trash-2"; label: "Remove"
                            onClicked: { root.picked(acct.index); root.removeAsked(acct.modelData) } }
            }
        }
    }
    // The kit's button, as Remove beside the accounts (#4102), on a row ground of its own that the keys light
    Rectangle {
        readonly property bool here: root.current === root.accounts.length
        width: root.width
        height: add.height + 16
        radius: root.c.radius
        color: root.c.rowFill(false, here, false, false)
        border.color: root.c.rowLine(false, here, false, true)
        border.width: root.c.rowFramed(here, true) ? 2 : 1
        AppButton {
            id: add
            x: 8; anchors.verticalCenter: parent.verticalCenter
            c: root.c
            glyph: "plus"; label: "Add Google account"; tipAlign: "left"
            onClicked: { root.picked(root.accounts.length); root.addAsked() }
        }
    }
    Text { width: parent.width; wrapMode: Text.Wrap
           text: "Your Google calendars, read and written. Your iCloud account is Contacts'; a calendar by its address: calendar subscribe"
           color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption }
}
