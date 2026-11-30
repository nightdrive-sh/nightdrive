import QtQuick
import qs
import qs.kit

// The right side of a task's page: its Claude session's conversation (cli.py thread: your prompts, Claude's replies,
// its tool calls folded into one faint line per run of them: "3 steps · Bash, Read", a click opens them, Jari #3885),
// the newest at the bottom, and a field under it. What you write goes to the
// session: typed into its window while it runs, else the session is resumed with it (work.say).
Rectangle {
    id: thread
    required property var c
    property var lines: []
    property string kind: ""          // Status.state's kind
    property bool hasSession: false
    property int askedIn: 0           // another task whose session did this one's work and asks there (#3904)
    // A project manager's (PmPane, #3886) has its own heading, words before it starts and field's hint
    property string title: "Claude"
    // What the empty pane says (AppEmpty): its first line, and what to do next under it
    property string emptyTitle: hasSession ? "The session has said nothing yet."
                              : askedIn ? "No session of its own: #" + askedIn + "'s session did its work and asks there."
                                        : "No session yet."
    property string emptyText: hasSession ? ""
                             : askedIn ? "Asks in #" + askedIn + " → above takes you to it."
                                       : "Create plan talks it through with you first; Do task starts the work; Ask (a) asks Claude about it."
    property string hint: hasSession ? "Message Claude…" : "Message Claude: starts the session…"
    signal send(string text)
    signal leave()                    // Esc in the field
    property var ask: null            // what the turn waits to be allowed (PermitCard)
    signal answered(bool allow, var chosen)   // chosen: a question's answers (PermitCard)
    // A line of yours on its way (pending: sent, queued, failed; lib/pending.py, Outbox.qml, #3926): a failed one's
    // Retry and Discard
    signal retry(var line)
    signal discard(var line)
    signal openNumber(int n)          // a #N chip in another session's message (SessionMessage)
    function focusField() { field.forceActiveFocus() }

    // The tool calls between two messages as one row { kind: "tools", key, steps }; key: its first line's place, which
    // stays as lines are added, so a run opened stays open
    function grouped(all) {
        const out = []
        all.forEach((l, i) => {
            const last = out[out.length - 1]
            if (l.kind !== "tool") out.push(l)
            else if (last && last.kind === "tools") last.steps.push(l)
            else out.push({ kind: "tools", key: i, steps: [l] })
        })
        return out
    }
    property var opened: ({})
    function toggle(key) { const o = Object.assign({}, opened); o[key] = !o[key]; opened = o }
    // "3 steps · Bash, Read, Edit": the tools by name, each once, in the order they came
    function summary(steps) {
        const names = []
        for (const st of steps) {
            const n = (st.text || "").split(":")[0].trim()
            if (n && names.indexOf(n) < 0) names.push(n)
        }
        const failed = steps.filter(st => st.status === "error" || st.status === "denied").length
        return steps.length + (steps.length === 1 ? " step" : " steps") + (names.length ? "  ·  " + names.join(", ") : "")
             + (failed ? "  ·  " + failed + " failed" : "")
    }

    radius: 14
    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.6)
    border.width: 1
    border.color: c.divider

    Text {
        id: head
        x: 22; y: 18
        text: thread.title
        font.family: thread.c.font; font.pixelSize: 13; font.weight: Font.DemiBold
        color: thread.c.title
    }

    ListView {
        id: list
        anchors.top: head.bottom; anchors.topMargin: 12
        anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: permit.top; anchors.bottomMargin: 22     // 10 more over the field (Jari, #3885)
        anchors.leftMargin: 22; anchors.rightMargin: 22
        clip: true
        spacing: 14
        // As a chat: laid out from the bottom, the newest first in the model, so the newest is in sight and stays
        // there as lines come; scrolling up reads back
        verticalLayoutDirection: ListView.BottomToTop
        model: thread.grouped(thread.lines).reverse()
        boundsBehavior: Flickable.StopAtBounds
        // A conversation that fits doesn't scroll: laid out from the bottom, the touchpad's scroll would pull it to
        // the top and the view put it back, a jump each time
        interactive: contentHeight > height
        TouchScroll { view: list; enabled: list.contentHeight > list.height }
        delegate: Item {
            id: said
            required property var modelData
            // Another session's message (transcript.said_line's "from", #3938): the user's turn, but not yours
            readonly property var from: modelData.from || null
            readonly property bool mine: modelData.role === "user" && !from
            readonly property bool tool: modelData.kind === "tools"
            readonly property bool open: tool && !!thread.opened[modelData.key]
            readonly property string pending: mine ? modelData.pending || "" : ""
            readonly property bool failed: pending === "failed"
            width: list.width
            // Steps sit closer under the message they follow than the list's spacing: the row is 7 px lower than its
            // lines, which reach up into the gap (Jari, #3885); indented, as they belong to that message
            height: tool ? steps.implicitHeight - 7 : from ? note.implicitHeight
                 : bubble.height + (mark.visible ? mark.height + 6 : 0)
            Column {
                id: steps
                visible: said.tool
                anchors.bottom: parent.bottom
                x: 12
                width: parent.width - 12
                spacing: 6
                Text {
                    width: parent.width
                    text: (said.open ? "⌄  " : "›  ") + (said.tool ? thread.summary(said.modelData.steps) : "")
                    elide: Text.ElideRight
                    font.family: thread.c.mono; font.pixelSize: 12
                    // Quiet even when a step failed: "1 failed" says so, the opened steps show which in red
                    color: stepsHover.hovered ? thread.c.dim : thread.c.faint
                    HoverHandler { id: stepsHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: thread.toggle(said.modelData.key) }
                }
                Repeater {
                    model: said.open ? said.modelData.steps : []
                    Text {
                        required property var modelData
                        width: steps.width
                        leftPadding: 18
                        text: modelData.text
                        elide: Text.ElideRight
                        font.family: thread.c.mono; font.pixelSize: 12
                        color: modelData.status === "error" || modelData.status === "denied" ? thread.c.danger : thread.c.faint
                    }
                }
            }
            Rectangle {
                id: bubble
                visible: !said.tool && !said.from
                anchors.right: said.mine ? parent.right : undefined
                width: said.mine ? Math.min(parent.width * 0.85, words.implicitWidth + 28) : parent.width
                // Yours: 10 above, 8 below (the line height leaves room under the text); Claude's: its MessageText
                height: said.mine ? words.implicitHeight + 18 : reply.implicitHeight + (pics.visible ? pics.height + 10 : 0)
                radius: 12
                // On its way: faint until the session has it; one that didn't go, red
                opacity: said.pending && !said.failed ? 0.5 : 1
                color: !said.mine ? "transparent"
                     : said.failed ? Qt.rgba(thread.c.danger.r, thread.c.danger.g, thread.c.danger.b, 0.16)
                                   : Qt.rgba(thread.c.primary.r, thread.c.primary.g, thread.c.primary.b, 0.16)
                border.width: said.failed ? 1 : 0
                border.color: Qt.rgba(thread.c.danger.r, thread.c.danger.g, thread.c.danger.b, 0.5)
                AppText {
                    id: words
                    visible: said.mine
                    x: 14; y: 10
                    width: Math.min(implicitWidth, list.width * 0.85 - 28)
                    c: thread.c
                    content: said.mine ? said.modelData.text : ""
                    lineHeight: 1.3
                    font.pixelSize: 14
                }
                MessageText {
                    id: reply
                    visible: !said.mine
                    width: parent.width
                    c: thread.c
                    text: said.mine || said.tool || said.from ? "" : said.modelData.text || ""
                }
                // The pictures a reply names (/tmp/… screenshots), shown big on a click (#3893)
                FileRefs {
                    id: pics
                    y: reply.implicitHeight + 10
                    width: parent.width
                    c: thread.c
                    text: said.mine || said.tool || said.from ? "" : said.modelData.text || ""
                }
            }
            SessionMessage {
                id: note
                visible: !!said.from
                width: parent.width
                c: thread.c
                from: said.from || ({})
                text: said.from ? said.modelData.text || "" : ""
                onOpenNumber: n => thread.openNumber(n)
            }
            // Under a line on its way: Queued (it waits for the session's next turn), or why it didn't go and Retry
            Row {
                id: mark
                visible: said.pending === "queued" || said.failed
                anchors.right: parent.right; anchors.rightMargin: 4
                y: bubble.height + 6
                spacing: 14
                Text {
                    width: Math.min(implicitWidth, list.width * 0.85 - (said.failed ? 140 : 0))
                    elide: Text.ElideRight
                    text: said.failed ? "Not sent" + (said.modelData.error ? ": " + said.modelData.error : "") : "Queued"
                    font.family: thread.c.font; font.pixelSize: 12
                    color: said.failed ? thread.c.danger : thread.c.faint
                }
                Repeater {
                    model: said.failed ? [{ text: "Retry", act: "retry" }, { text: "Discard", act: "discard" }] : []
                    Text {
                        required property var modelData
                        text: modelData.text
                        font.family: thread.c.font; font.pixelSize: 12; font.weight: Font.DemiBold
                        color: tap.hovered ? thread.c.title : modelData.act === "retry" ? thread.c.primary : thread.c.dim
                        HoverHandler { id: tap; cursorShape: Qt.PointingHandCursor }
                        TapHandler {
                            onTapped: modelData.act === "retry" ? thread.retry(said.modelData) : thread.discard(said.modelData)
                        }
                    }
                }
            }
        }
    }
    AppEmpty {
        anchors.centerIn: list
        visible: thread.lines.length === 0
        room: list.width - 40
        c: thread.c
        title: thread.emptyTitle
        text: thread.emptyText
    }

    PermitCard {
        id: permit
        c: thread.c
        ask: thread.ask
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: box.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: visible ? 10 : 0
        onAnswered: (allow, chosen) => thread.answered(allow, chosen)
    }
    Rectangle {
        id: box
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
        height: Math.max(46, field.contentHeight + 26)
        radius: 12
        color: thread.c.solid
        border.width: 1
        border.color: field.activeFocus ? Qt.rgba(thread.c.primary.r, thread.c.primary.g, thread.c.primary.b, 0.6) : thread.c.divider
        // The whole box is the field's: a click anywhere in it puts the keys there, at the end of what is written
        // (the text itself is one line high, a small target)
        HoverHandler { cursorShape: Qt.IBeamCursor }
        TapHandler {
            onTapped: if (!field.activeFocus) { field.forceActiveFocus(); field.cursorPosition = field.length }
        }
        TextEdit {
            id: field
            anchors.left: parent.left; anchors.right: sendGlyph.left
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: 16; anchors.rightMargin: 10
            wrapMode: TextEdit.Wrap
            font.family: thread.c.font; font.pixelSize: 14
            color: thread.c.title
            selectionColor: thread.c.sel
            Text {
                visible: !field.text && !field.activeFocus
                // A question waiting: what is written answers it (shell.qml send)
                text: thread.ask && thread.ask.tool === "AskUserQuestion" ? "Or write your answer…" : thread.hint
                font: field.font
                color: thread.c.faint
            }
            // ⏎ sends, ⇧⏎ a new line
            Keys.onPressed: e => {
                if (TextKeys.key(e, field)) return
                // ⌘C with nothing selected here copies what is selected in the thread (AppSelection, #3936)
                if (field.selectedText === "" && AppSelection.isCopy(e) && AppSelection.copy()) { e.accepted = true; return }
                if (e.key === Qt.Key_Escape) { field.focus = false; thread.leave(); e.accepted = true; return }
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    const text = field.text.trim()
                    if (text) { thread.send(text); field.text = "" }
                    e.accepted = true
                }
            }
        }
        Text {
            id: sendGlyph
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("arrow-up")
            font.family: Icons.familyMedium; font.pixelSize: 16
            color: field.text.trim() ? thread.c.primary : thread.c.faint
            TapHandler { onTapped: { const t = field.text.trim(); if (t) { thread.send(t); field.text = "" } } }
        }
    }
}
