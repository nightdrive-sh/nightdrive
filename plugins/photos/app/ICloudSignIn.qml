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
    property string waits: ""               // what Apple is waited for: "next", "show", or the phone's id a text is asked to
    readonly property bool busy: waits !== ""
    property string wrong: ""
    property var ask: null                  // what Apple asks for: { phones: [{ id, number }], sent, sms, wrong }
    readonly property bool texted: !!ask && ask.sms !== null
    readonly property var phone: texted ? ask.phones.find(p => p.id === ask.sms) || null : null

    function open() {
        step = "account"; wrong = ""; ask = null; waits = ""
        password.text = ""; code.clear()
        if (!account.text && icloud.status && icloud.status.account) account.text = icloud.status.account
        visible = true
        focusFirst()
    }
    function focusFirst() { const f = step === "code" ? code : account.text ? password : account; f.input.forceActiveFocus(); f.input.selectAll() }
    // The fields are off while Apple is waited for: the panel has the keys, for Esc
    function wait(what) { waits = what; wrong = ""; forceActiveFocus() }
    function end() { const p = tried; tried = null; if (p) p.running = false; password.text = ""; code.clear() }
    function close() { const done = step === "unread"; end(); visible = false; if (done) settled(); else closed() }
    function back() { if (step !== "code") { close(); return } end(); step = "account"; ask = null; waits = ""; wrong = ""; focusFirst() }
    function next() {
        if (step === "unread") { close(); return }
        if (busy) return
        wrong = ""
        if (step === "account") {
            if (!account.text.trim()) { account.input.forceActiveFocus(); return }
            if (!password.text) { password.input.forceActiveFocus(); return }
            wait("next")
            tried = one.createObject(root, { first: JSON.stringify({ account: account.text.trim(), password: password.text }) })
            password.text = ""
            return
        }
        if (code.whole) answer({ code: code.text }, "next")
    }
    function answer(what, waited) { if (!tried || busy) return; wait(waited); tried.say(what) }

    property var tried: null                // the try under way
    function heard(got) {
        if (got.ask) {
            const was = ask
            ask = got.ask
            const typed = waits === "next" && step === "code"
            waits = ""
            step = "code"
            wrong = ask.wrong && typed ? "That was not the right code. Try again." : !ask.sent ? (was ? "Apple didn’t send a code that way." : "Apple didn’t send a code to your devices.") : ""
            code.clear()
            code.input.forceActiveFocus()
            return
        }
        waits = ""
        tried = null
        code.clear()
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
        AppField { id: account; width: parent.width; c: root.c; label: "Apple account"; hint: "its email address"; enabled: !root.busy; opacity: enabled ? 1 : 0.45; onAccepted: password.input.forceActiveFocus(); onEscaped: root.back() }
        AppField { id: password; width: parent.width; c: root.c; label: "Password"; enabled: !root.busy; opacity: enabled ? 1 : 0.45; input.echoMode: TextInput.Password; onAccepted: root.next(); onEscaped: root.back() }
        Said {
            color: root.c.dim; font.pixelSize: Theme.size.small
            text: "Your password is sent only to Apple and is not saved. This computer stays signed in. Sign out before you give it to someone else."
        }
        Said {
            visible: root.busy && !!root.icloud.status && !root.icloud.status.installed
            color: root.c.dim; font.pixelSize: Theme.size.small
            text: "Photos also installs icloudpd, the program it reads iCloud with. The first time takes a moment."
        }
    }
    Column {
        visible: root.step === "code"
        width: parent.width
        spacing: 14
        Said { text: root.phone ? "Apple sent a code as a text message to " + root.phone.number + "." : "Apple shows a code on your devices. Allow the sign-in there, then type the code here." }
        AppCodeField { id: code; width: parent.width; c: root.c; enabled: !root.busy; wrong: root.wrong !== ""; onAccepted: root.next(); onEscaped: root.back() }
        Flow {
            width: parent.width
            spacing: 4
            Text { height: 28; rightPadding: 4; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText; text: "No code?"; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim }
            Repeater {
                model: root.ask ? root.ask.phones : []
                AppButton {
                    required property var modelData
                    readonly property bool asked: root.waits === String(modelData.id)
                    enabled: !root.busy; busy: asked
                    c: root.c; quiet: true; glyph: asked ? "loader-circle" : ""; label: asked ? "Asking Apple…" : "Text " + modelData.number
                    onClicked: root.answer({ sms: modelData.id }, String(modelData.id))
                }
            }
            AppButton {
                readonly property bool asked: root.waits === "show"
                enabled: !root.busy; busy: asked
                c: root.c; quiet: true; glyph: asked ? "loader-circle" : ""; label: asked ? "Asking Apple…" : root.texted ? "Show It on My Devices" : "Show It Again"
                onClicked: root.answer({ sms: null }, "show")
            }
        }
    }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.wrong }
    Row {
        anchors.right: parent.right
        spacing: 8
        AppButton { visible: root.step !== "unread"; c: root.c; large: true; quiet: true; panelAnswer: true; label: root.step === "code" ? "Back" : "Cancel"; cap: "Esc"; onClicked: root.back() }
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            enabled: !root.busy && (root.step !== "code" || code.whole); busy: root.waits === "next"
            glyph: busy ? "loader-circle" : ""
            label: busy ? "Waiting for Apple…" : root.step === "unread" ? "Close" : root.step === "code" ? "Continue" : "Sign In"; cap: "⏎"
            onClicked: root.next()
        }
    }
}
