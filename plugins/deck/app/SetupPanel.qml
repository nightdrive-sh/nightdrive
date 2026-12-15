import QtQuick
import qs
import qs.kit

// The first start: Deck plays as it is; your own Spotify app and a few words about your taste make the
// rest work. Enter (or the button)
// opens Claude Code in a terminal to set up what is missing (`deck-window setup`); Esc or a click outside puts it
// aside, and Curated's own button offers it again. Its own file as a panel over the window, as CuratePanel; the window
// shows it while CurateSetup's setupOffer holds.
AppPanel {
    id: root
    required property var win
    readonly property var setup: win.setup
    c: win.look
    onVisibleChanged: if (visible) forceActiveFocus()
    onOutsideTapped: setup.dismissSetup()
    // With the Spotify app there the taste is Claude's beside the music: the offer goes once that pane can open (review
    // of #5215: without a Claude it stays, and the toast says why)
    function answer() {
        if (setup.hasApp && win.claudeCan) setup.dismissSetup()
        setup.startSetup()
    }
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) answer()
        else if (e.key === Qt.Key_Escape) setup.dismissSetup()
        e.accepted = true
    }
    Text { text: root.setup.hasApp ? "Curated: albums picked for you" : "Set up Deck"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.text; font.family: c.font; font.pixelSize: Theme.size.small
        text: root.setup.setupStarted
            ? "Claude opens in a terminal and goes through it with you. When it's done, Curated's New list makes your first list here."
            : root.setup.hasApp
            ? "Deck plays your Spotify as it is. Curated adds a list of albums you haven't heard, each with a reason why it is there for you, picked by Claude from what you tell about your taste and play in Deck. Tell Claude beside the music (⌘J) the bands and albums you love: it keeps them for Curated."
            : "Deck plays your Spotify as it is. Two things make the rest work: your own Spotify app (free, a couple of minutes), for likes, search without Spotify's shared limits and Curated; and your taste, for Curated: a list of albums you haven't heard, each with a reason, picked by Claude from what you tell it and play in Deck. Claude can set them up with you in a terminal, a step at a time. You sign in to Spotify only in your browser."
    }
    // The kit's large pill answers with their keys as caps, as Files' Print panel's (#4927, #4969); a Flow, so a narrow
    // window's card puts Not now under the other
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true; glyph: "sparkles"; cap: "⏎"
            label: root.setup.hasApp ? "Tell Claude your taste" : root.setup.setupStarted ? "Open Claude again" : "Set up with Claude"
            onClicked: root.answer()
        }
        AppButton {
            c: root.c; large: true; quiet: true; panelAnswer: true; cap: "Esc"
            label: root.setup.setupStarted ? "Close" : "Not now"
            onClicked: root.setup.dismissSetup()
        }
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "Later: Curated (⌘2) has the same button. To do it yourself: Deck's README, " + (root.setup.hasApp ? "" : "Create your own Spotify app and ") + "Setting up Curated."
    }
}
