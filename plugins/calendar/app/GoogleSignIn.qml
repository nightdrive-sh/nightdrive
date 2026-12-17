import QtQuick
import Quickshell.Io

// A Google account's sign-in from the window (#4081): `calendar google NAME [ADDRESS --client-id ID]`, the client secret
// on its stdin when the account is new (it goes into the keyring there, as the command's own question would put it),
// then the browser (lib/google.py's loopback), the sync, and the ICS calendars moved into the account. One at a time:
// Settings' Sign in again and the Add panel share it. What it prints tells the phase: the address the browser opens
// (shown, should no browser come), "Signed in", "Syncing". Cancel stops it: bin/calendar passes the TERM on to the
// sign-in's server, which would otherwise wait out its five minutes.
Item {
    id: root
    required property var app
    property string name: ""            // the account being signed in; "" when none
    property string phase: ""           // "starting", "browser", "signed" (the token is kept), "sync"
    property string url: ""             // the sign-in's address
    property string secret: ""          // for a new account: written to stdin, then forgotten
    property bool cancelled: false
    readonly property bool busy: proc.running
    readonly property bool signedIn: phase === "signed" || phase === "sync"
    // ok: all done; signedIn: the token was kept even if the sync after failed; error: the command's last word on it
    signal finished(string name, bool ok, bool signedIn, string error)

    function start(account, args, secretText) {
        if (proc.running) return false
        name = account; phase = "starting"; url = ""; cancelled = false; secret = secretText || ""
        proc.command = [app.command, "google", account].concat(args || [])
        proc.running = true
        return true
    }
    function cancel() { if (proc.running) { cancelled = true; proc.running = false } }
    function openAgain() { if (url !== "") Qt.openUrlExternally(url) }

    Process {
        id: proc
        stdinEnabled: true
        onStarted: { write(root.secret); root.secret = ""; stdinEnabled = false }   // the end of stdin ends secret-tool's read
        stdout: SplitParser {
            onRead: line => {
                if (/^https:\/\//.test(line)) { root.url = line.trim(); root.phase = "browser" }
                else if (/^Signed in/.test(line)) root.phase = "signed"
                else if (/^Syncing/.test(line)) root.phase = "sync"
            }
        }
        stderr: StdioCollector { id: errors }
        onExited: code => {
            const last = errors.text.trim().split("\n").pop().replace(/^calendar: /, "")
            const n = root.name, signed = root.signedIn || code === 0
            root.name = ""; root.phase = ""; root.url = ""; stdinEnabled = true
            root.finished(n, code === 0, signed, root.cancelled ? "Cancelled" : (last || "The sign-in didn't finish"))
        }
    }
}
