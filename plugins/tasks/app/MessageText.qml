import QtQuick
import Quickshell
import qs
import qs.kit
import "kit/Markdown.js" as Markdown

// Claude's reply in the conversation (Thread.qml): its Markdown, with each fenced code block taken out as a block of
// its own, two sizes under the text, and a copy button in its top right corner. In one rich text a block can't hold a
// button, so the reply is cut at its fences and each piece shown on its own. "✅ Valmis: #N" as its very last line is
// a card under the rest (DoneCard, #4091); the same words anywhere else stay words.
Column {
    id: root
    required property var c
    property string text: ""
    property int textSize: Theme.size.text
    property var linkMenu: null        // the thread's AppLinkMenu: a right click on a link opens it (#4085)
    property var tasks: []             // the window's tasks: the done card's title
    property int own: 0                // the thread's own task: its done card is only Done · #N
    signal openNumber(int n)           // the done card clicked
    spacing: 12

    // The finished turn's line (the user's CLAUDE.md: exactly "✅ Valmis: #N", last), trailing blank lines aside. The
    // emoji may come with its variation selector. Only the last line: quoted or mentioned mid-reply, it stays text.
    readonly property var done: /(^|\n)\u2705\uFE0F? Valmis: #(\d+)\s*$/.exec(text)
    readonly property int doneNumber: done ? +done[2] : 0
    readonly property string body: done ? text.slice(0, done.index) : text

    // [{ code, text }] in order: the words between the fences, and each block's lines (an unclosed one to the end)
    function parts(md) {
        const out = []
        let words = [], code = null
        const flushWords = () => { if (words.join("").trim()) out.push({ code: false, text: words.join("\n") }); words = [] }
        for (const line of md.replace(/\r\n?/g, "\n").split("\n")) {
            if (/^\s*(```|~~~)/.test(line)) {
                if (code === null) { flushWords(); code = [] }
                else { out.push({ code: true, text: code.join("\n") }); code = null }
            } else if (code !== null) code.push(line)
            else words.push(line)
        }
        if (code !== null) out.push({ code: true, text: code.join("\n") })
        flushWords()
        return out
    }

    Repeater {
        model: root.parts(root.body)
        delegate: Item {
            id: part
            required property var modelData
            width: root.width
            height: modelData.code ? block.height : words.implicitHeight

            // Selectable, as every text of the thread (AppText, #3936)
            AppText {
                id: words
                visible: !part.modelData.code
                width: parent.width
                c: root.c
                rich: true
                content: part.modelData.code ? "" : Markdown.html(part.modelData.text, root.c)
                lineHeight: 1.3
                font.pixelSize: root.textSize
                linkMenu: root.linkMenu
                onLinkActivated: link => Qt.openUrlExternally(link)
            }
            Rectangle {
                id: block
                visible: part.modelData.code
                width: parent.width
                height: code.implicitHeight + 24
                radius: 8
                color: root.c.code
                property bool copied: false
                AppText {
                    id: code
                    x: 12; y: 12
                    width: parent.width - 24 - copy.width - 8    // clear of the copy button
                    c: root.c
                    content: part.modelData.code ? part.modelData.text : ""
                    wrapMode: TextEdit.WrapAnywhere
                    lineHeight: 1.3
                    font.family: root.c.mono; font.pixelSize: root.textSize - 2
                    color: root.c.accent
                }
                Text {
                    id: copy
                    anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                    text: Icons.g(block.copied ? "copy-check" : "copy")
                    font.family: Icons.familyLight; font.pixelSize: 15
                    color: block.copied ? root.c.primary : copyHover.hovered ? root.c.title : root.c.dim
                    HoverHandler { id: copyHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler {
                        onTapped: {
                            Quickshell.execDetached(["wl-copy", "--", part.modelData.text])
                            block.copied = true
                            copiedTimer.restart()
                        }
                    }
                }
                Timer { id: copiedTimer; interval: 1200; onTriggered: block.copied = false }
            }
        }
    }
    DoneCard {
        visible: root.doneNumber > 0
        width: Math.min(root.width, implicitWidth)
        c: root.c
        number: root.doneNumber
        tasks: root.tasks
        own: root.own
        onOpen: n => root.openNumber(n)
    }
}
