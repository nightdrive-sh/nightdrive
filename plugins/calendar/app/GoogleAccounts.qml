import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Settings' Google accounts (#4081): each [google NAME] of calendars.conf with its address, how its sign-in stands and what mends it, and
// Add under them. The state is `calendar google --json` at once (the keyring's), then `--check` (Google's answer to a refresh: a token
// Google signed out is "expired"). ⏎ on a row presses its first button (the kit's), ⌫ removes the account (SettingsPanel's keys).
AppSettingsSection {
    id: root
    required property var app
    required property QtObject signIn       // GoogleSignIn, shared with the Add panel
    property var accounts: []
    signal addAsked()
    signal removeAsked(var account)
    signal changed()                        // the accounts were read: a row may be gone
    title: "Google accounts"

    function load() { quick.running = true }
    // The account of a row of Settings, asked about; false on another row
    function removeAt(row) {
        if (!row || !row.account) return false
        if (!row.busy) removeAsked(row.account)
        return true
    }
    function parse(text) { try { accounts = JSON.parse(text) } catch (e) {} changed() }
    // How the account stands, and what to do about it
    function said(a) {
        if (signIn.name === a.name)
            return signIn.signedIn ? "Signed in. Syncing your calendars…"
                 : signIn.phase === "browser" ? "Continue in the browser to sign in." : "Opening the browser…"
        if (a.state === "expired") return "Google signed you out. Sign in again to keep these calendars in sync."
        if (a.state === "signed_out") return "Not signed in. Sign in to sync its calendars."
        if (a.off) return "Signed in, but turned off. Its calendars aren’t shown."
        if (a.state === "unknown") return "Signed in, but the check with Google failed" + (a.problem ? ": " + a.problem : ".")
        return "Signed in. " + (a.calendars === 1 ? "1 calendar." : a.calendars + " calendars.")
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

    Repeater {
        // By name, so that a row stays, and the keys on it, when only its state is read anew
        model: ScriptModel { values: root.accounts.map(a => a.name) }
        delegate: AppSettingsRow {
            id: row
            required property string modelData
            readonly property var account: root.accounts.find(a => a.name === modelData) || ({ name: modelData, address: "", state: "", calendars: 0 })
            readonly property bool busy: root.signIn.name === modelData
            readonly property bool out: account.state === "expired" || account.state === "signed_out"
            c: root.c
            glyph: "circle-user"; title: account.address
            tone: busy ? "" : out ? "bad" : account.state === "unknown" ? "warn" : ""
            note: root.said(account)
            // Off until there is a page to open, rather than hidden: a second ⏎ would press Cancel
            AppButton { c: root.c; visible: row.busy; enabled: root.signIn.phase === "browser"; glyph: "external-link"
                        label: "Open again"; tip: "Open the sign-in in the browser again"; onClicked: root.signIn.openAgain() }
            AppButton { c: root.c; visible: row.busy; label: "Cancel"; onClicked: root.signIn.cancel() }
            AppButton { c: root.c; visible: !row.busy; enabled: !root.signIn.busy; strong: row.out; glyph: "log-in"
                        label: row.account.state === "signed_out" ? "Sign in" : "Sign in again"; onClicked: root.signIn.start(row.account.name, []) }
            AppButton { c: root.c; visible: !row.busy; quiet: true; glyph: "trash-2"; label: "Remove"; cap: "⌫"; onClicked: root.removeAsked(row.account) }
        }
    }
    AppSettingsRow {
        c: root.c
        glyph: "plus"; title: "Add a Google account"
        note: "Changes you make here also show in Google Calendar. iCloud accounts are added in Contacts."
        AppButton { c: root.c; label: "Add"; onClicked: root.addAsked() }
    }
}
