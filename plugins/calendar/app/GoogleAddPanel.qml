import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Settings › Add Google account (#4081): what `calendar google NAME ADDRESS` asks in a terminal, as a form. The address,
// a name for the account (from the address's domain, until typed), the OAuth client's ID and secret (README.md › Your
// calendars: the user makes the client in Google Cloud; the link opens that part). Sign in runs the command with the
// secret on stdin (GoogleSignIn), which puts it in the keyring; the panel then waits for the browser and the sync.
// A sign-in that fails before a token is kept takes the half-added account away again, so the form can be fixed and
// tried again; one whose sync fails after keeps it (signed in: Settings' Sign in again or ⌘R mend it).
AppPanel {
    id: root
    required property var app
    required property QtObject signIn
    property var taken: []                  // the accounts' names already in calendars.conf
    property string problem: ""
    property bool nameTyped: false
    readonly property bool waiting: signIn.busy && signIn.name === name.text
    readonly property string helpUrl: "https://github.com/nightdrive-sh/nightdrive/blob/main/plugins/calendar/README.md#your-calendars"
    signal done(bool added, string name)
    cardWidth: 520
    onOutsideTapped: if (!waiting) done(false, "")

    function open(names) {
        taken = names || []
        address.text = ""; name.text = ""; clientId.text = ""; secret.text = ""; problem = ""; nameTyped = false
        visible = true
        address.input.forceActiveFocus()
    }
    // feature.fi → feature; me@gmail.com → gmail
    function suggest(addr) {
        const domain = (addr.split("@")[1] || "").split(".")[0].toLowerCase().replace(/[^a-z0-9_]/g, "_").replace(/^_+/, "")
        return domain
    }
    function check() {
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(address.text.trim())) return "An address: you@example.com"
        if (!/^[a-z0-9][a-z0-9_]*$/.test(name.text)) return "A name: a-z, 0-9 and _"
        if (taken.indexOf(name.text) >= 0) return "There is an account called " + name.text + " already"
        if (!/\.apps\.googleusercontent\.com$/.test(clientId.text.trim())) return "A client ID ends in .apps.googleusercontent.com"
        if (secret.text.trim() === "") return "The client's secret"
        return ""
    }
    function go() {
        if (waiting) return
        problem = check()
        if (problem !== "") return
        signIn.start(name.text, [address.text.trim(), "--client-id", clientId.text.trim()], secret.text.trim())
    }
    function cancel() { if (waiting) signIn.cancel(); else { secret.text = ""; done(false, "") } }

    Connections {
        target: root.signIn
        function onFinished(n, ok, signedIn, error) {
            if (!root.visible || n !== name.text) return
            if (signedIn) { secret.text = ""; root.done(true, n); if (!ok) root.app.say(error, false, true); return }
            // Nothing kept but the section and the client secret: gone again, so a retry starts clean
            remover.command = [root.app.command, "google", n, "--remove"]
            remover.running = true
            root.problem = error
        }
    }
    Process { id: remover }

    Keys.onEscapePressed: cancel()

    Text { width: parent.width; text: "Add Google account"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: "Calendar signs in through an OAuth client of your own, a Desktop app client in Google Cloud with the CalDAV API on."
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    AppButton { c: root.c; quiet: true; glyph: "book-open"; label: "How to make one"; onClicked: Qt.openUrlExternally(root.helpUrl) }
    AppField {
        id: address; c: root.c; width: parent.width; label: "Address"; hint: "your Google account"
        enabled: !root.waiting
        input.onTextEdited: if (!root.nameTyped) name.text = root.suggest(text)
        onAccepted: root.go(); onEscaped: root.cancel()
    }
    AppField {
        id: name; c: root.c; width: parent.width; label: "Name"; hint: "a-z, 0-9 and _: the account's in calendar commands"
        enabled: !root.waiting
        input.onTextEdited: root.nameTyped = true
        onAccepted: root.go(); onEscaped: root.cancel()
    }
    AppField {
        id: clientId; c: root.c; width: parent.width; label: "Client ID"; hint: "….apps.googleusercontent.com"
        enabled: !root.waiting
        onAccepted: root.go(); onEscaped: root.cancel()
    }
    AppField {
        id: secret; c: root.c; width: parent.width; label: "Client secret"; hint: "kept in the login keyring"
        enabled: !root.waiting
        input.echoMode: TextInput.Password
        onAccepted: root.go(); onEscaped: root.cancel()
    }
    // Waiting for the browser and the sync, in the quiet colour; what went wrong as the kit's failure note
    AppNote {
        visible: root.waiting
        width: parent.width
        c: root.c
        tone: root.c.dim
        glyph: "loader"
        closable: false
        text: root.signIn.phase === "sync" ? "Signed in. Syncing your calendars…"
            : root.signIn.phase === "signed" ? "Signed in"
            : "Sign in as " + address.text.trim() + " in the browser…"
    }
    AppNote {
        visible: !root.waiting && root.problem !== ""
        width: parent.width
        c: root.c
        text: root.problem
        onDismissed: root.problem = ""
    }
    // The answers as PrintPanel's (#4927): the kit's large pills with their keys as caps, the one it leads to first
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true; visible: !root.waiting
            glyph: "log-in"; label: "Sign in"; cap: "⏎"
            onClicked: root.go()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true; visible: root.waiting && root.signIn.url !== ""
            glyph: "external-link"; label: "Open the sign-in again"
            onClicked: root.signIn.openAgain()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.cancel()
        }
    }
}
