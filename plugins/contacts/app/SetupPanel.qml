import QtQuick
import qs
import qs.kit

// Contacts' first start, before an account: ⏎ (or the button) opens Claude Code in a terminal, which sets one up with
// you by README.md (`contacts setup`); Esc, Not now or a click outside puts it aside for this run, as Deck's does, and
// Settings' Add an account with Claude offers it again. Its answers are the kit's large pill AppButtons with their keys
// as caps, as Files' Print panel's (#4927).
AppPanel {
    id: root
    required property var app           // the window: offerSetup, setupStarted, startSetup(), setupDismissed
    visible: app.offerSetup
    onOutsideTapped: app.setupDismissed = true
    Keys.onPressed: e => {
        if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !e.isAutoRepeat) root.app.startSetup()
        else if (e.key === Qt.Key_Escape) root.app.setupDismissed = true
        e.accepted = true
    }
    Text { text: "Set up your contacts"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.text; font.family: c.font; font.pixelSize: Theme.size.small
        text: root.app.setupStarted
            ? "Claude opens in a terminal and goes through it with you. When it's done, your contacts show here."
            : "Contacts keeps your iCloud or Google contacts on this computer, fetched from the account. Claude can set it up with you in a terminal, a step at a time. Your password goes only into the login keyring, never to Claude."
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true; glyph: "sparkles"; cap: "⏎"
            label: root.app.setupStarted ? "Open Claude again" : "Set up with Claude"
            onClicked: root.app.startSetup()
        }
        AppButton {
            c: root.c; large: true; quiet: true; panelAnswer: true; cap: "Esc"
            label: root.app.setupStarted ? "Close" : "Not now"
            onClicked: root.app.setupDismissed = true
        }
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "Later: Settings (⌘,) has the same button. To do it yourself: Launcher › System › Set up Nightdrive shows the steps one at a time."
    }
}
