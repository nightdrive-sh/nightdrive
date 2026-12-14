import QtQuick
import qs
import qs.kit

// Before the first word to Claude beside the list (#5133): what it reads and where that goes, as ⌘⇧C's first time says it
// (Compose.qml), and that nothing is done without you. Also what stands there while Access keeps mail from Claude (closed).
// ⏎ or the button starts; Esc goes back to the list. Over the pane's empty conversation, under its heading.
Rectangle {
    id: root
    required property QtObject c
    property bool closed: false             // Access › Mail › Read: No
    property bool asks: false               // Ask: each message of yours asks once
    signal start()
    signal leave()
    color: c.solid
    radius: 13
    TapHandler {}                           // what is under it takes no click
    Keys.onPressed: e => {
        if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !closed) { if (!e.isAutoRepeat) start() }
        else if (e.key === Qt.Key_Escape) leave()
        else return
        e.accepted = true
    }
    Flickable {
        id: view
        anchors.fill: parent
        anchors.margins: 22
        clip: true
        contentHeight: words.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: view }
        Column {
            id: words
            width: view.width
            y: Math.max(0, (view.height - implicitHeight) / 3)
            spacing: 14
            component Words: Text {
                textFormat: Text.PlainText
                width: parent.width
                wrapMode: Text.Wrap
                lineHeight: 1.25
                color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
            }
            Words {
                text: root.closed ? "Claude can't read your mail" : "Claude reads your mail here"
                color: root.c.title; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
            }
            Words {
                visible: root.closed
                text: "Settings › Claude › Access › Mail says No to reading. Allow it there, or let it ask, to talk about your mail here."
            }
            Words {
                visible: !root.closed
                text: "To answer you it searches this account's mail and reads the threads your question needs, at most 30 for one message. "
                      + "What it reads goes to Anthropic, under the terms of your Claude account, and the conversation stays in Claude Code's "
                      + "history on this computer."
            }
            Words {
                visible: !root.closed
                text: "It leaves out Spam and Trash (unless you have them open), codes, card numbers and passwords, and the senders you keep "
                      + "from it in Settings › Claude › Access › Mail."
                      + (root.asks ? " Access asks you once for each message you write." : "")
            }
            Words {
                visible: !root.closed
                text: "It can't send, delete or move anything. It proposes, and you accept. Mail is written by others and can try to mislead "
                      + "it, so read a reply it wrote before you send it."
            }
            AppButton {
                visible: !root.closed
                c: root.c
                large: true; strong: true
                glyph: "bot"; label: "Start"; cap: "⏎"
                onClicked: root.start()
            }
        }
    }
}
