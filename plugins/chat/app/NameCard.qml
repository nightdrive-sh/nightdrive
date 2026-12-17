import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// One's name on the network of the conversation open (#5158), over the field: offered once, at the first join there,
// never as a form before anything works. Reserving it takes an email and, where the network mails a code, the code:
// no commands, no password typed (reserve.py makes it, soju keeps it). A name someone else has there is said with
// the one the network gave instead, and another can be picked for that network alone. A network that can't reserve
// names says so, once. Gone with Not now or OK.
Rectangle {
    id: root
    required property QtObject c
    required property QtObject chat
    property string network: ""
    signal escaped()
    signal copyPassword(string password)        // the window's clipboard, kept out of its history
    property alias fieldText: field.text        // the window's IPC, for pictures

    readonly property var name: network ? chat.nameOn(network) : null
    readonly property var nick: network ? chat.nickOn(network) : null
    readonly property string netName: chat.networkName(network)
    // The taken name first: until it is settled, a reservation would reserve the wrong one
    readonly property string mode: nick && nick.taken ? "taken" : name && name.state ? name.state : ""
    property bool askEmail: false               // the offer's Reserve pressed: the email asked
    // The code asked for right after Reserve: the keys go there, as the user's next step is to type it
    onModeChanged: { askEmail = false; field.text = ""; if (mode === "code") Qt.callLater(focusField); wantPassword() }
    onNetworkChanged: { askEmail = false; wantPassword() }
    // Reserved: the password shown on the card, once, so the user knows it (Jari, 15.12.2026); chatd sends it on asking
    function wantPassword() { if (mode === "done" && !(name && name.password)) chat.showPassword(network, "card") }
    readonly property bool fieldShown: mode === "code" || mode === "taken" || (mode === "offer" && askEmail)
    visible: mode !== ""
    implicitHeight: col.implicitHeight + 28
    radius: 12
    color: c.raised             // a card a step up, as the field below it; a tint hid the field's frame
    border.color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.3)

    function focusField() { if (fieldShown) field.input.forceActiveFocus() }
    function submit() {
        const v = field.text.trim()
        if (mode === "taken") { if (v) chat.rename(network, v) }
        else if (mode === "code") { if (v) chat.confirmCode(network, v) }
        else if (mode === "offer" && askEmail) { if (v) chat.reserve(network, v) }
    }

    readonly property string title: {
        const n = name ? name.nick : ""
        switch (mode) {
        case "taken": return nick.wanted + " is taken on " + netName
        case "offer": return "Reserve " + n + " on " + netName + "?"
        case "asking": return "Asking " + netName + "…"
        case "code": return "Type the code " + netName + " sent"
        case "link": return "Open the link in " + netName + "'s mail"
        case "browser": return "One step is on " + netName + "'s web page"
        case "done": return n + " is yours on " + netName
        case "none": return "Names can't be reserved on " + netName
        case "unknown": return "Chat can't reserve names on " + netName + " yet"
        }
        return ""
    }
    readonly property string words: {
        switch (mode) {
        case "taken": return "Someone else has it there, so for now you're " + nick.nick + " on " + netName
            + ". Pick another name for " + netName + ", or keep " + nick.nick + ". Your other places keep " + nick.wanted + "."
        case "offer": return name.why + (askEmail ? " " + netName + " sends a mail to confirm it's you: it isn't shown to anyone." : "")
        case "asking": return "A moment."
        case "code": return "It went to " + name.email + " and comes in a minute or two: look in the spam folder too. Its link does the same: Chat sees it the next time it opens."
        case "link": return "It went to " + name.email + ". Once it's opened, Chat logs you in by itself whenever it connects."
        case "browser": return "The name is yours, and Chat logs you in by itself. To keep it, " + netName
            + " asks you to solve a puzzle on its page, which shows you're a person; then press Done."
        case "done": return "Chat logs you in by itself whenever it connects: there's nothing to do on " + netName + "'s side."
            + " You need the password only to use the name from another app"
            + (name.keyring === "saved" ? ". It's in your keyring too, as “Chat: " + netName + " " + name.nick + "” (Passwords and Keys)."
               : name.keyring === "no" ? ". It couldn't go in your keyring, so keep it somewhere safe." : ".")
            + " Later: ⋯ › Show the password."
        // QuakeNet's (#5221): its accounts don't keep a name, which its entry says in a line of its own
        case "none": return name.own_why || "Someone else may use your name there while you're away."
        case "unknown": return name.why
        }
        return ""
    }

    Keys.onEscapePressed: root.escaped()

    ColumnLayout {
        id: col
        x: 16; y: 14
        width: parent.width - 32
        spacing: 0
        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.title
            font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold   // #5174
            color: root.c.title
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: 6
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            lineHeight: 1.15
            text: root.words
            // A step over the kit's body: the card's few lines are what the user reads to decide (Jari, #5209)
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.dim
        }
        Text {
            visible: text !== ""
            Layout.fillWidth: true
            Layout.topMargin: 6
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.mode === "taken" ? (root.nick.why || "") : root.name && root.name.error ? root.name.error : ""
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.danger
        }
        // The network's own words when Chat can't tell what they mean (#5210): shown whole, not as an error, as they
        // may say it worked
        Text {
            visible: text !== "" && root.mode !== "taken"
            Layout.fillWidth: true
            Layout.topMargin: 6
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            lineHeight: 1.15
            text: root.name && root.name.note ? root.name.note : ""
            font.family: root.c.font; font.pixelSize: Theme.size.body
            color: root.c.text
        }
        // The password, on the done card: in the mono font, selectable, with Copy beside OK
        TextEdit {
            visible: root.mode === "done" && !!root.name && !!root.name.password
            Layout.topMargin: 10
            readOnly: true; selectByMouse: true
            textFormat: TextEdit.PlainText
            text: root.name && root.name.password ? root.name.password : ""
            font.family: root.c.mono; font.pixelSize: Theme.size.text
            color: root.c.title
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
        }
        AppField {
            id: field
            visible: root.fieldShown
            Layout.fillWidth: true
            Layout.topMargin: 14
            c: root.c
            // AppPrompt's size, filled darker than the card: at 32 px with only an edge it hardly showed (Jari, #5209)
            large: true; ground: root.c.solid
            label: root.mode === "taken" ? "Another name on " + root.netName : root.mode === "code" ? "The code" : "Your email"
            hint: root.mode === "code" ? "as the mail has it" : ""
            onAccepted: root.submit()
            onEscaped: root.escaped()
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 14
            spacing: 8
            Item { Layout.fillWidth: true }
            AppButton {
                // The way out: Not now on what asks, Keep on a taken name, OK on what was only said
                visible: root.mode !== "asking"
                c: root.c; large: true; quiet: true
                label: root.mode === "taken" ? "Keep " + root.nick.nick
                     : root.mode === "offer" || root.mode === "code" ? "Not now"
                     : root.mode === "browser" ? "Done" : "OK"
                onClicked: root.mode === "taken" ? root.chat.rename(root.network, root.nick.nick) : root.chat.dismissName(root.network)
            }
            AppButton {
                visible: root.mode === "done" && !!root.name && !!root.name.password
                c: root.c; large: true; glyph: "copy"; label: "Copy the password"
                onClicked: root.copyPassword(root.name.password)
            }
            AppButton {
                visible: root.mode === "offer" || root.mode === "code" || root.mode === "taken" || root.mode === "browser"
                c: root.c; large: true; strong: true
                label: root.mode === "browser" ? "Open the page"
                     : root.mode === "code" ? "Confirm"
                     : root.mode === "taken" ? "Use this name"
                     : root.askEmail ? "Reserve" : "Reserve…"
                enabled: !root.fieldShown || field.text.trim() !== ""
                onClicked: {
                    if (root.mode === "browser") Qt.openUrlExternally(root.name.url)
                    else if (root.mode === "offer" && !root.askEmail) { root.askEmail = true; Qt.callLater(root.focusField) }
                    else root.submit()
                }
            }
        }
    }
}
