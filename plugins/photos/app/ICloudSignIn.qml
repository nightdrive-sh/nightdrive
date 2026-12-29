import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Signing in to iCloud: the Apple account and its password, then the code Apple shows on the user's devices or sends to a phone. The
// password goes to `photos icloud signin` on its stdin and nowhere else, and the field is emptied as it goes. Each try is a process of
// its own, ended when the panel closes: Apple counts them, so nothing here tries again by itself.
AppPanel {
    id: root
    required property var icloud            // ICloud.qml
    signal closed()
    signal settled()                        // signed in
    visible: false
    cardWidth: 540
    spacing: 18
    property string step: "account"         // "code", or "unread": signed in, but the photos can't be read
    property bool busy: false
    property string wrong: ""
    property var ask: null                  // what Apple asks for: { phones: [{ id, number }], sent, sms, wrong }
    readonly property bool texted: !!ask && ask.sms !== null
    readonly property var phone: texted ? ask.phones.find(p => p.id === ask.sms) || null : null

    function open() {
        step = "account"; wrong = ""; ask = null; busy = false
        password.text = ""; code.text = ""
        if (!account.text && icloud.status && icloud.status.account) account.text = icloud.status.account
        visible = true
        focusFirst()
    }
    function focusFirst() { const f = step === "code" ? code : account.text ? password : account; f.input.forceActiveFocus(); f.input.selectAll() }
    function end() { const p = tried; tried = null; if (p) p.running = false; password.text = ""; code.text = "" }
    function close() { const done = step === "unread"; end(); visible = false; if (done) settled(); else closed() }
    function back() { if (step !== "code") { close(); return } end(); step = "account"; ask = null; busy = false; wrong = ""; focusFirst() }
    function next() {
        if (step === "unread") { close(); return }
        if (busy) return
        wrong = ""
        if (step === "account") {
            if (!account.text.trim()) { account.input.forceActiveFocus(); return }
            if (!password.text) { password.input.forceActiveFocus(); return }
            busy = true
            tried = one.createObject(root, { first: JSON.stringify({ account: account.text.trim(), password: password.text }) })
            password.text = ""
            return
        }
        const digits = code.text.replace(/\D/g, "")
        if (digits.length !== 6) { wrong = "The code has six digits."; code.input.forceActiveFocus(); return }
        answer({ code: digits })
    }
    function answer(what) { if (!tried) return; busy = true; wrong = ""; tried.say(what) }

    property var tried: null                // the try under way
    function heard(got) {
        if (got.ask) {
            const was = ask
            ask = got.ask
            busy = false
            step = "code"
            wrong = ask.wrong && code.text ? "That wasn’t the code." : !ask.sent ? (was ? "Apple didn’t send a code that way." : "Apple didn’t send a code to your devices.") : ""
            code.text = ""
            code.input.forceActiveFocus()
            return
        }
        busy = false
        tried = null
        code.text = ""
        if (got.account) {
            icloud.signed()
            if (got.error) { step = "unread"; wrong = got.error.text; forceActiveFocus() }
            else { visible = false; settled() }
            return
        }
        step = "account"
        ask = null
        wrong = got.error ? got.error.text : "Photos’ command failed."
        focusFirst()
    }
    Component {
        id: one
        Process {
            id: process
            property string first
            property bool began: false
            property var got: null
            running: true
            command: [root.icloud.store.command, "icloud", "signin", "--stdin"]
            stdinEnabled: true
            function say(what) { write(JSON.stringify(what) + "\n") }
            stdout: SplitParser {
                onRead: line => {
                    let d
                    try { d = JSON.parse(line) } catch (e) { return }
                    if (d.ask) { if (root.tried === process) root.heard(d) } else process.got = d
                }
            }
            stderr: StdioCollector { id: why }
            onStarted: { began = true; write(first + "\n"); first = "" }
            onExited: finish(got || { error: { kind: "failed", text: why.text.trim().split("\n").pop().replace(/^photos: /, "") || "Photos’ command failed." } })
            onRunningChanged: if (!running && !began) finish({ error: { kind: "failed", text: "Photos’ command couldn’t start." } })
            // One given up says nothing here, but it may have signed in just before
            function finish(got) { if (root.tried === process) root.heard(got); else root.icloud.refresh(); destroy() }
        }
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
    Said {
        text: root.step === "account" ? "Sign in to iCloud" : root.step === "code" ? "The code from Apple" : "Signed in, but the photos can’t be read"
        color: root.c.title; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }

    Column {
        visible: root.step === "account"
        width: parent.width
        spacing: 14
        AppField { id: account; width: parent.width; c: root.c; label: "Apple account"; hint: "its email address"; input.readOnly: root.busy; onAccepted: password.input.forceActiveFocus(); onEscaped: root.back() }
        AppField { id: password; width: parent.width; c: root.c; label: "Password"; input.readOnly: root.busy; input.echoMode: TextInput.Password; onAccepted: root.next(); onEscaped: root.back() }
        Said {
            color: root.c.dim; font.pixelSize: Theme.size.small
            text: "The password goes to Apple only, and isn’t saved. What stays on this computer is a session that only you can read and that is left out of backups. Whoever has it can read your iCloud data, so sign out if you give the computer away."
        }
        Said {
            visible: root.busy
            color: root.c.dim; font.pixelSize: Theme.size.small
            text: root.icloud.status && !root.icloud.status.installed ? "Installing icloudpd, by which Photos reads iCloud, and signing in. This takes a moment the first time." : "Signing in…"
        }
    }
    Column {
        visible: root.step === "code"
        width: parent.width
        spacing: 14
        Said { text: root.phone ? "Apple sent a code as a text message to " + root.phone.number + "." : "Apple shows a code on your devices. Allow the sign-in there, and write the code here." }
        AppField { id: code; width: Math.min(parent.width, 220); c: root.c; label: "Code"; hint: "six digits"; input.inputMethodHints: Qt.ImhDigitsOnly; onAccepted: root.next(); onEscaped: root.back() }
        Flow {
            width: parent.width
            spacing: 8
            Repeater {
                model: root.ask ? root.ask.phones : []
                AppButton {
                    required property var modelData
                    enabled: !root.busy
                    c: root.c; quiet: true; label: "Text " + modelData.number
                    onClicked: { root.answer({ sms: modelData.id }); code.input.forceActiveFocus() }
                }
            }
            AppButton { enabled: !root.busy; c: root.c; quiet: true; label: root.texted ? "Show It on My Devices" : "Show It Again"; onClicked: { root.answer({ sms: null }); code.input.forceActiveFocus() } }
        }
    }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.wrong }
    Row {
        anchors.right: parent.right
        spacing: 8
        AppButton { visible: root.step !== "unread"; c: root.c; large: true; quiet: true; panelAnswer: true; label: root.step === "code" ? "Back" : "Cancel"; cap: "Esc"; onClicked: root.back() }
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            enabled: !root.busy; busy: root.busy
            glyph: root.busy ? "loader-circle" : ""
            label: root.busy ? "Signing In…" : root.step === "unread" ? "Close" : root.step === "code" ? "Continue" : "Sign In"; cap: "⏎"
            onClicked: root.next()
        }
    }
}
