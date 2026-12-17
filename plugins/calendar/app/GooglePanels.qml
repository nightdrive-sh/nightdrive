import QtQuick
import Quickshell.Io
import qs.kit

// The Google accounts' panels over the window, for Settings (SettingsPanel): the sign-in (GoogleSignIn), Add Google
// account (GoogleAddPanel) and Remove, which asks first. Out of shell.qml to keep it small (#5132).
Item {
    id: root
    required property var win
    required property Item behind
    required property var settings          // SettingsPanel
    readonly property alias signIn: googleSignIn
    function add(names) { googleAdd.open(names) }
    function remove(a) { googleRemove.account = a; googleRemove.visible = true }
    anchors.fill: parent

    // A Google account's sign-in, Settings' and the Add panel's: the toast says how it ended
    GoogleSignIn {
        id: googleSignIn
        app: root.win
        onFinished: (n, ok, signedIn, error) => {
            if (ok) { root.win.reload(); root.win.say("Signed in to " + n + ", and synced") }
            else if (!googleAdd.visible) root.win.say(error === "Cancelled" ? "Sign-in cancelled" : error, false, error !== "Cancelled")
        }
    }
    GoogleAddPanel {
        id: googleAdd
        behind: root.behind
        c: root.win.look
        app: root.win
        signIn: googleSignIn
        visible: false
        onDone: (added, n) => {
            visible = false
            root.settings.load()
            if (root.settings.visible) root.settings.forceActiveFocus()
        }
    }
    AppConfirm {
        id: googleRemove
        property var account: ({})
        behind: root.behind
        c: root.win.look
        visible: false
        question: "Remove " + (account.address || "") + "?"
        detail: "Its calendars leave this computer, and its sign-in the keyring. They stay on Google, and calendar google or Add Google account brings them back."
        action: "Remove"
        onAnswered: ok => {
            visible = false
            if (ok) { googleRemover.command = [root.win.command, "google", account.name, "--remove"]; googleRemover.running = true }
            if (root.settings.visible) root.settings.forceActiveFocus()
        }
    }
    Process {
        id: googleRemover
        stderr: StdioCollector { id: removeErrors }
        onExited: code => {
            root.win.reload()
            root.win.say(code === 0 ? "Removed " + googleRemove.account.address : removeErrors.text.trim().split("\n").pop(), false, code !== 0)
        }
    }
}
