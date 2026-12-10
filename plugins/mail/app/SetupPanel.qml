import QtQuick
import qs
import qs.kit

// Mail's first start, before an account: Enter (or the button) opens Claude Code in a terminal, which sets it up with
// you by README.md (`nightmail setup`). Apart from shell.qml, which shows it while win.needsAccount.
AppPanel {
    id: setup
    required property var win
    property bool setupStarted: false
    function startSetup() { setup.setupStarted = true; win.mailer.nightmail(["setup"], () => {}) }
    visible: win.needsAccount
    c: win.look
    Keys.onPressed: e => {
        if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !e.isAutoRepeat) setup.startSetup()
        e.accepted = true
    }
    Text { text: "Set up your email account"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.text; font.family: c.font; font.pixelSize: Theme.size.small
        text: setup.setupStarted
            ? "Claude opens in a terminal and goes through it with you. When it's done, your inbox shows here."
            : "Mail keeps your mail on this computer, fetched from your provider. Claude can set up the account with you in a terminal, a step at a time: it asks your address and writes the settings. Your password goes only into the login keyring, never to Claude."
    }
    // The kit's large strong answer with its key as a cap (#4968), as Contacts' first start; no Esc: there is
    // nothing to go back to before an account
    AppButton {
        c: win.look; large: true; strong: true; panelAnswer: true
        glyph: "sparkles"; label: setup.setupStarted ? "Open Claude again" : "Set up with Claude"; cap: "⏎"
        onClicked: setup.startSetup()
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "To do it yourself: Mail's README has the steps (plugins/mail/README.md in Nightdrive)."
    }
}
