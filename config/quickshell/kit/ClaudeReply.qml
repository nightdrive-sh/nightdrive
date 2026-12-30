import QtQuick
import Quickshell
import qs
import "Markdown.js" as Markdown
import "CodeBlock.js" as CodeBlock

// Claude's reply in a conversation (ClaudeThread): its Markdown, with each fenced code block taken out as a block of
// its own, two sizes under the text, and a copy button in its top right corner. In one rich text a block can't hold a
// button, so the reply is cut at its fences and each piece shown on its own. An app adds its own under it (Tasks'
// MessageText: the done card) by giving the thread its own reply that wraps this one.
// refs (a RegExp with the g flag, its first group the id) makes what it matches a link outside code, and a click on one
// openRef(id): for an app's own names in a reply (a draft's id in Story, #4118; a task's #N in Tasks, #4148). Not inside
// code, a link or an address (Markdown.refLinks). A right click on one copies its id (AppLinkMenu). refTip (id => its
// words) gives one a tip when the pointer rests on it: a task's title in Tasks (#4170). refDone (id => true or false)
// marks one that is done, dimmer and with a check for its # (AppText.refDone, refPills): a task done in Tasks (#6369).
Column {
    id: root
    required property var c
    property string text: ""
    property int textSize: Theme.size.text
    property var linkMenu: null        // the thread's AppLinkMenu: a right click on a link opens it (#4085)
    property var refs: null
    property var refTip: null
    property var refDone: null
    property bool refPills: false
    // Only refs are links: a web or mail address is text, shown whole (Mail's Claude, #5133: Markdown.refsOnly)
    property bool refsOnly: false
    // How a code block's lines wrap: anywhere by default, as code has long words; a command (Tasks' Yours to do,
    // #4463) wraps at a space where one is near, so "systemctl" isn't cut in two
    property int codeWrap: TextEdit.WrapAnywhere
    signal openRef(string id)
    spacing: 12

    readonly property string refScheme: "ref:"
    function open(link) {
        if (link.startsWith(refScheme)) root.openRef(decodeURIComponent(link.slice(refScheme.length)))
        else if (!root.refsOnly) Qt.openUrlExternally(link)
    }
    function html(md) {
        const rich = Markdown.html(Markdown.refLinks(md, refs), c)
        // A bare address ("phoronix.com") a link as a whole one is (#5398); with refsOnly none is
        return refsOnly ? Markdown.refsOnly(rich) : Markdown.domainLinks(rich, c)
    }
    // AppText.linkTip: a ref's own tip, none on an address
    function tip(link) {
        return link.startsWith(refScheme) ? refTip(decodeURIComponent(link.slice(refScheme.length))) || "" : ""
    }

    // [{ code, text }] in order: the words between the fences, and each block's text without the indent
    // a list gave it (CodeBlock.js, #6216; an unclosed one to the end)
    function parts(md) {
        const out = []
        let words = [], code = null, fence = ""
        const flushWords = () => { if (words.join("").trim()) out.push({ code: false, text: words.join("\n") }); words = [] }
        for (const line of md.replace(/\r\n?/g, "\n").split("\n")) {
            if (/^\s*(```|~~~)/.test(line)) {
                if (code === null) { flushWords(); code = []; fence = line }
                else { out.push({ code: true, text: CodeBlock.text(fence, code) }); code = null }
            } else if (code !== null) code.push(line)
            else words.push(line)
        }
        if (code !== null) out.push({ code: true, text: CodeBlock.text(fence, code) })
        flushWords()
        return out
    }

    Repeater {
        model: root.parts(Markdown.liftLines(root.text))     // a command alone on its line is a block too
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
                content: part.modelData.code ? "" : root.html(part.modelData.text)
                lineHeight: 1.3
                font.pixelSize: root.textSize
                linkMenu: root.linkMenu
                linkTip: root.refTip ? root.tip : null
                refDone: root.refDone
                refPills: root.refPills
                onLinkActivated: link => root.open(link)
            }
            Rectangle {
                id: block
                visible: part.modelData.code
                width: parent.width
                height: code.implicitHeight + 24
                radius: 8
                color: root.c.codeBlock
                property bool copied: false
                AppText {
                    id: code
                    x: 12; y: 12
                    width: parent.width - 24 - copy.width - 8    // clear of the copy button
                    c: root.c
                    content: part.modelData.code ? part.modelData.text : ""
                    wrapMode: root.codeWrap
                    lineHeight: 1.3
                    font.family: root.c.mono; font.pixelSize: root.textSize - 2
                    color: root.c.accent
                }
                Text {
                    id: copy
                    textFormat: Text.PlainText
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
}
