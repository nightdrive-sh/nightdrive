import QtQuick
import qs
import "ClaudePasted.js" as Pasted
import "ClaudeItems.js" as Items

// One row of ClaudeThread's conversation (#5396, split from it): your message (its pictures and files, and Queued,
// Sent or Not sent with Retry under a line on its way), Claude's reply (the app's reply Component, else ClaudeReply),
// another session's message (fromReply), what the app added in the conversation as its cards (ClaudeItemCard, #5469),
// or a run of tool steps folded into one faint line that a click opens.
// pane is the ClaudeThread, view its ListView (rows, follow), menu its AppLinkMenu.
Item {
    id: said
    required property int n
    required property var pane
    required property var view
    required property var menu
    readonly property var modelData: view.rows[n] || ({})
    // Another session's message (transcript.said_line's "from", #3938): the user's turn, but not yours
    readonly property var from: modelData.from || null
    readonly property bool mine: modelData.role === "user" && !from
    readonly property bool tool: modelData.kind === "tools"
    // What the app added here (ClaudeItems.js): a card each, in place of the line's words
    readonly property var things: Items.items(modelData, pane.taskCards)
    readonly property bool open: tool && !!pane.opened[modelData.key]
    readonly property string pending: mine ? modelData.pending || "" : ""
    readonly property bool failed: pending === "failed"
    // Yours, without its file lines, which show as thumbnails and chips (ClaudePasted.js)
    readonly property var parts: mine ? Pasted.split(modelData.text) : ({ text: "", files: [] })
    width: view.width
    // Steps sit closer under the message they follow than the list's spacing: the row is 7 px lower than its
    // lines, which reach up into the gap (Jari, #3885); indented, as they belong to that message
    height: tool ? steps.implicitHeight - 7 : things.length ? cards.implicitHeight : from ? note.implicitHeight
         : bubble.height + (mark.visible ? mark.height + 6 : 0)
    onHeightChanged: view.follow.hold()
    Column {
        id: steps
        visible: said.tool
        anchors.bottom: parent.bottom
        x: 12
        width: parent.width - 12
        spacing: 6
        Text {
            textFormat: Text.PlainText
            width: parent.width
            text: (said.open ? "⌄  " : "›  ") + (said.tool ? pane.summary(said.modelData.steps) : "")
            elide: Text.ElideRight
            font.family: pane.c.mono; font.pixelSize: Theme.size.caption
            // Quiet even when a step failed: "1 failed" says so, the opened steps show which in red
            color: stepsHover.hovered ? pane.c.dim : pane.c.faint
            HoverHandler { id: stepsHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: pane.toggle(said.modelData.key) }
        }
        Repeater {
            model: said.open ? said.modelData.steps : []
            Text {
                required property var modelData
                textFormat: Text.PlainText
                width: steps.width
                leftPadding: 18
                text: modelData.text
                elide: Text.ElideRight
                font.family: pane.c.mono; font.pixelSize: Theme.size.caption
                color: modelData.status === "error" || modelData.status === "denied" ? pane.c.danger : pane.c.faint
            }
        }
    }
    Rectangle {
        id: bubble
        visible: !said.tool && !said.from
        // Yours at the right edge, Claude's at the left. An x, not anchors.right: a row keeps its delegate when
        // its content changes (a pending line of yours whose place a session's message took, so the row is now
        // Claude's reply), and an anchor let go leaves x where it was, the reply shifted right and cut (#4174)
        x: said.mine ? parent.width - width : 0
        width: said.mine ? Math.min(parent.width * 0.85, Math.max(words.visible ? words.implicitWidth : 0,
                                                                  said.parts.files.length * 216 - 8) + 28)
                       : parent.width
        // Yours: 10 above, 8 below (the line height leaves room under the text), its pictures under the words;
        // Claude's: its reply (the app's, else ClaudeReply)
        height: said.mine ? (ownPics.visible ? ownPics.y + ownPics.height + 12 : words.implicitHeight + 18)
                          : reply.implicitHeight + (pics.visible ? pics.height + 10 : 0)
        radius: 12
        // On its way: faint until the session has it; one that didn't go, red
        opacity: said.pending && !said.failed ? 0.5 : 1
        color: !said.mine ? "transparent"
             : said.failed ? Qt.rgba(pane.c.danger.r, pane.c.danger.g, pane.c.danger.b, 0.16)
                           : pane.c.ownBubble
        border.width: said.failed ? 1 : 0
        border.color: Qt.rgba(pane.c.danger.r, pane.c.danger.g, pane.c.danger.b, 0.5)
        AppText {
            id: words
            visible: said.mine && said.parts.text !== ""
            x: 14; y: 10
            width: Math.min(implicitWidth, view.width * 0.85 - 28)
            c: pane.c
            content: said.parts.text
            links: !pane.refsOnly    // an address you wrote opens too (#3984)
            refs: pane.refs      // and an app's own names, as in its replies (#4148)
            linkTip: pane.refTip ? link => link.startsWith("ref:") ? pane.refTip(decodeURIComponent(link.slice(4))) || "" : "" : null
            refDone: pane.refDone || null      // the app's thread may have them (Tasks' Thread, #6369)
            refPills: pane.refPills === true
            linkMenu: said.menu
            onLinkActivated: link => {
                if (link.startsWith("ref:")) pane.openRef(decodeURIComponent(link.slice(4)))
                else if (!pane.refsOnly) Qt.openUrlExternally(link)
            }
            lineHeight: 1.3
            font.pixelSize: Theme.size.text
        }
        // The pictures you pasted, a click shows them big (#3937), and the files you dropped (#4172)
        AppFileRefs {
            id: ownPics
            x: 14
            y: words.visible ? words.implicitHeight + 22 : 10
            width: parent.width - 28
            c: pane.c
            files: said.parts.files
        }
        Loader {
            id: reply
            active: !said.mine && !said.tool && !said.from
            visible: active
            width: parent.width
            sourceComponent: pane.reply
            Binding { target: reply.item; property: "text"; value: said.modelData.text || ""; when: !!reply.item }
            Binding { target: reply.item; property: "linkMenu"; value: said.menu; when: !!reply.item }
        }
        // The pictures a reply names (/tmp/… screenshots), shown big on a click (#3893)
        AppFileRefs {
            id: pics
            y: reply.implicitHeight + 10
            width: parent.width
            c: pane.c
            text: said.mine || said.tool || said.from || pane.refsOnly ? "" : said.modelData.text || ""
        }
    }
    Column {
        id: cards
        visible: said.things.length > 0
        width: parent.width
        spacing: 6
        Repeater {
            model: said.things
            ClaudeItemCard {
                required property var modelData
                c: pane.c
                item: modelData
                itemLook: modelData.task ? (() => Items.taskLook(modelData)) : pane.itemLook
                onOpened: ref => modelData.task ? pane.openTask(ref) : pane.openItem(ref)
            }
        }
    }
    Loader {
        id: note
        active: !!said.from && !said.things.length
        visible: active
        width: parent.width
        sourceComponent: pane.fromReply
        Binding { target: note.item; property: "text"; value: said.modelData.text || ""; when: !!note.item }
        Binding { target: note.item; property: "linkMenu"; value: said.menu; when: !!note.item }
        Binding {
            target: note.item; property: "from"; value: said.from || ({})
            when: !!note.item && ("from" in note.item)
        }
    }
    // Under a line on its way: Sent (the running turn has it and reads it at its next step, #4308), Queued (it
    // waits for the session's next turn), or why it didn't go and Retry
    Row {
        id: mark
        visible: said.pending === "queued" || said.pending === "sent" || said.failed
        anchors.right: parent.right; anchors.rightMargin: 4
        y: bubble.height + 6
        spacing: 14
        Text {
            textFormat: Text.PlainText
            width: Math.min(implicitWidth, view.width * 0.85 - (said.failed ? 140 : 0))
            elide: Text.ElideRight
            text: said.failed ? "Not sent" + (said.modelData.error ? ": " + said.modelData.error : "") : said.pending === "sent" ? "Sent" : pane.editing && (said.modelData.whole || said.modelData.text) === pane.editing ? "Queued · editing" : "Queued"
            font.family: pane.c.font; font.pixelSize: Theme.size.caption
            color: said.failed ? pane.c.danger : pane.c.faint
        }
        Repeater {
            model: said.failed ? [{ text: "Retry", act: "retry" }, { text: "Discard", act: "discard" }] : []
            Text {
                required property var modelData
                textFormat: Text.PlainText
                text: modelData.text
                font.family: pane.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
                color: tap.hovered ? pane.c.title : modelData.act === "retry" ? pane.c.primary : pane.c.dim
                HoverHandler { id: tap; cursorShape: Qt.PointingHandCursor }
                TapHandler {
                    onTapped: modelData.act === "retry" ? pane.retry(said.modelData) : pane.discard(said.modelData)
                }
            }
        }
    }
}
