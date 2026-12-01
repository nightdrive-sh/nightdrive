import QtQuick
import qs
import qs.kit
import "Pasted.js" as Pasted

// The right side of a task's page: its Claude session's conversation (cli.py thread: your prompts, Claude's replies,
// its tool calls folded into one faint line per run of them: "3 steps · Bash, Read", a click opens them, Jari #3885),
// the newest at the bottom, and a field under it. What you write goes to the
// session: typed into its window while it runs, else the session is resumed with it (work.say). A picture pasted (⌘V)
// or dropped on the field goes with it (PasteBox, #3937), as a thumbnail under the field until then and in your line after.
Rectangle {
    id: thread
    required property var c
    property var lines: []
    property string kind: ""          // Status.state's kind
    property bool hasSession: false
    // Its turn runs (#4005): Working, turning, as the thread's last line, under what Claude has said so far. A task's
    // page and the PM's pane (#4048) say it here, not in their headings.
    property bool working: false
    property int askedIn: 0           // another task whose session did this one's work and asks there (#3904)
    // A project manager's (PmPane, #3886) has its own heading, words before it starts and field's hint
    property string title: "Claude"
    // What the empty pane says (AppEmpty): its first line, and what to do next under it
    // A session outside Tasks that works on it (Status.outside, #3994: a terminal's), shown in place of "No session
    // yet" with its state and a button to its terminal: {name, kind, label, address}, null for none
    property var outside: null
    signal showOutside()
    readonly property bool inTerminal: !hasSession && !askedIn && !!outside
    property string emptyTitle: hasSession ? "The session has said nothing yet."
                              : askedIn ? "No session of its own: #" + askedIn + "'s session did its work and asks there."
                              : outside ? "Worked on in a terminal: " + (outside.name || "a Claude session")
                                        : "No session yet."
    property string emptyText: hasSession ? ""
                             : askedIn ? "Asks in #" + askedIn + " → above takes you to it."
                             : outside ? (outside.kind === "ended" ? outside.label + ": its terminal has closed. Do task starts a session here."
                                          : outside.kind === "working" ? "Do task would start a second session beside it."
                                                                       : outside.label + ". Do task would start a second session beside it.")
                                       : "Do task starts the work; Ask (a) has Create plan, which talks it through with you first, and questions to Claude about it."
    property bool reopens: false       // a done task's: a message opens it again and is its session's turn (#4015)
    property string hint: reopens ? "Message Claude: opens the task again…"
                        : hasSession ? "Message Claude…"
                        : inTerminal && outside.kind !== "ended" ? "Message Claude: starts a session here, beside the terminal's…"
                                                                 : "Message Claude: starts the session…"
    signal send(string text)
    // A button under the empty pane's words that starts the session without a line written (the PM's Start, #3961);
    // "": none
    property string startLabel: ""
    property string startKey: ""      // its key, as a cap in the button (#4039): "▷ Start [S]"
    property bool starting: false
    signal start()
    property var toast: null
    property var pasteWhere: []       // where a pasted picture is kept (PasteBox.where): the task's, the project's
    signal pasted()
    signal leave()                    // Esc in the field
    property var ask: null            // what the turn waits to be allowed (PermitCard)
    signal answered(bool allow, var chosen)   // chosen: a question's answers (PermitCard)
    // A line of yours on its way (pending: sent, queued, failed; lib/pending.py, Outbox.qml, #3926): a failed one's
    // Retry and Discard
    signal retry(var line)
    signal discard(var line)
    signal openNumber(int n)          // a #N chip in another session's message (SessionMessage), a reply's done card
    property var tasks: []            // the window's tasks: a done card's title (DoneCard, #4091)
    property int own: 0               // a task's page: its number, whose done card opens nothing (the PM's: 0)
    property alias draft: field.text  // what is written, kept over a reload (ViewKeep, #4011)
    function focusField() { field.forceActiveFocus() }
    // A press anywhere in the window outside the field's box (outside the card, while its buttons have the keys) takes
    // the keys from it, so the window's keys work again and what is written stays (#3947: x went into the PM's field)
    function letGo(scenePoint) {
        const inside = it => {
            const p = it.mapFromItem(null, scenePoint.x, scenePoint.y)
            return p.x >= 0 && p.y >= 0 && p.x < it.width && p.y < it.height
        }
        if (field.activeFocus && !inside(box)) { field.focus = false; leave() }
        else if (permit.keyAt >= 0 && !inside(permit)) leave()
    }
    // → from the page (#3947): the keys to the question card's first button when one waits, else into the field
    function focusForward() { if (!permit.takeKeys()) focusField() }
    // ⏎ or the arrow: the words and the pictures under the field, when there is either; while a queued message is
    // being changed, the new words in its place (emptied: it goes)
    function submit() {
        const text = field.text.trim()
        if (editing) {
            const old = editing
            stopEditing()
            if (text === old && !pastes.files.length) { field.text = ""; return }     // unchanged: as it was
            thread.edit(old, pastes.files.length ? pastes.message(text) : text)
            field.text = ""
            return
        }
        if (!text && !pastes.files.length) return
        thread.send(pastes.message(text))
        field.text = ""
    }

    // ↑ in the empty field (#4052): your last message still queued for the next turn comes back into the field, to
    // change; ⏎ puts the new words in its place in the queue, Esc leaves it as it was. ↑ again before a change, on
    // the first line, the one queued before it. Only a queued one: what the session has taken is said.
    property string editing: ""        // the queued message's words being changed, "" when none
    signal edit(string old, string text)
    property string where: ""          // whose thread (a task's id, a project's): another's ends the change
    onWhereChanged: if (editing) { stopEditing(); field.text = "" }
    function queuedAt(text, before) {
        for (let i = (before < 0 ? lines.length : before) - 1; i >= 0; i--) {
            const l = lines[i]
            if (l.role === "user" && l.kind === "text" && l.pending === "queued" && !l.from && (text === null || l.text === text))
                return i
        }
        return -1
    }
    // Whether the change's message is still in the queue: the turn may take it meanwhile, and ⏎ then sends it anew
    readonly property bool editGone: editing !== "" && queuedAt(editing, -1) < 0
    function editQueued() {
        const unchanged = editing !== "" && field.text === editing
        if (field.text !== "" && !(unchanged && field.cursorRectangle.y <= 0)) return false
        const i = queuedAt(null, unchanged ? queuedAt(editing, -1) : -1)
        if (i < 0) return unchanged       // the first one already: ↑ stays with it
        editing = lines[i].text
        field.text = editing
        field.cursorPosition = field.length
        return true
    }
    function stopEditing() { editing = "" }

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
        font.family: thread.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: thread.c.title
    }

    ListView {
        id: list
        anchors.top: head.bottom; anchors.topMargin: 12
        anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: workingSlot.top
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
        // No dragging with the mouse: a press and drag selects text (in a message, or from its blank side) instead of
        // moving the thread. The wheel, the touchpad (TouchScroll) and a finger on a touch screen still scroll (#3998).
        acceptedButtons: Qt.NoButton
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
            // Yours, without its picture lines, which show as thumbnails (Pasted.js)
            readonly property var parts: mine ? Pasted.split(modelData.text) : ({ text: "", files: [] })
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
                    font.family: thread.c.mono; font.pixelSize: Theme.size.caption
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
                        font.family: thread.c.mono; font.pixelSize: Theme.size.caption
                        color: modelData.status === "error" || modelData.status === "denied" ? thread.c.danger : thread.c.faint
                    }
                }
            }
            Rectangle {
                id: bubble
                visible: !said.tool && !said.from
                anchors.right: said.mine ? parent.right : undefined
                width: said.mine ? Math.min(parent.width * 0.85, Math.max(words.visible ? words.implicitWidth : 0,
                                                                          said.parts.files.length * 216 - 8) + 28)
                               : parent.width
                // Yours: 10 above, 8 below (the line height leaves room under the text), its pictures under the words;
                // Claude's: its MessageText
                height: said.mine ? (ownPics.visible ? ownPics.y + ownPics.height + 12 : words.implicitHeight + 18)
                                  : reply.implicitHeight + (pics.visible ? pics.height + 10 : 0)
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
                    visible: said.mine && said.parts.text !== ""
                    x: 14; y: 10
                    width: Math.min(implicitWidth, list.width * 0.85 - 28)
                    c: thread.c
                    content: said.parts.text
                    links: true            // an address you wrote opens too (#3984)
                    linkMenu: linkMenu
                    onLinkActivated: link => Qt.openUrlExternally(link)
                    lineHeight: 1.3
                    font.pixelSize: Theme.size.text
                }
                // The pictures you pasted, a click shows them big (#3937)
                FileRefs {
                    id: ownPics
                    x: 14
                    y: words.visible ? words.implicitHeight + 22 : 10
                    width: parent.width - 28
                    c: thread.c
                    files: said.parts.files
                }
                MessageText {
                    id: reply
                    visible: !said.mine
                    width: parent.width
                    c: thread.c
                    linkMenu: linkMenu
                    tasks: thread.tasks
                    own: thread.own
                    onOpenNumber: n => thread.openNumber(n)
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
                linkMenu: linkMenu
                from: said.from || ({})
                tasks: thread.tasks
                own: thread.own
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
                    text: said.failed ? "Not sent" + (said.modelData.error ? ": " + said.modelData.error : "") : thread.editing && said.modelData.text === thread.editing ? "Queued · editing" : "Queued"
                    font.family: thread.c.font; font.pixelSize: Theme.size.caption
                    color: said.failed ? thread.c.danger : thread.c.faint
                }
                Repeater {
                    model: said.failed ? [{ text: "Retry", act: "retry" }, { text: "Discard", act: "discard" }] : []
                    Text {
                        required property var modelData
                        text: modelData.text
                        font.family: thread.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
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
    // Working while the turn runs (#4005): the thread's last line, under the list rather than in it, so it stays in
    // sight as the newest line does (a ListView header there sat below the view's end), and before the first word
    Item {
        id: workingSlot
        anchors.left: list.left; anchors.right: list.right
        anchors.bottom: permit.top; anchors.bottomMargin: 22     // 10 more over the field (Jari, #3885)
        height: thread.working && thread.lines.length ? threadWorking.height + 14 : 0
        WorkingLine { id: threadWorking; visible: parent.height > 0; anchors.bottom: parent.bottom }
    }
    AppEmpty {
        anchors.centerIn: list
        visible: thread.lines.length === 0
        room: list.width - 40
        c: thread.c
        title: thread.emptyTitle
        text: thread.emptyText
        Item { width: 1; height: 8; visible: startButton.visible || terminalButton.visible }
        AppButton {
            id: terminalButton
            anchors.horizontalCenter: parent.horizontalCenter
            visible: thread.inTerminal && thread.outside.address !== ""
            c: thread.c
            strong: true
            glyph: "square-terminal"
            label: "Show terminal"
            onClicked: thread.showOutside()
        }
        // A terminal's session at work (#3994), or this one's before it has said a word: Working under the card
        Item { width: 1; height: 14; visible: emptyWorking.visible }
        WorkingLine {
            id: emptyWorking
            anchors.horizontalCenter: parent.horizontalCenter
            visible: thread.working || thread.inTerminal && thread.outside.kind === "working"
        }
        AppButton {
            id: startButton
            anchors.horizontalCenter: parent.horizontalCenter
            visible: thread.startLabel !== "" && !thread.hasSession
            c: thread.c
            strong: true
            large: true                    // a page's size: its label and glyph read better at the pane's middle (Jari, #4039)
            glyph: "play"
            cap: thread.startKey
            label: thread.startLabel
            busy: thread.starting
            onClicked: if (!thread.starting) thread.start()
        }
    }

    component WorkingLine: Row {
        id: wl
        spacing: 8
        // working only while shown: a hidden mark would still keep Spin's clock running (StatusMark counts it)
        StatusMark { c: thread.c; kind: wl.visible ? "working" : ""; anchors.verticalCenter: parent.verticalCenter }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "Working"
            font.family: thread.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: thread.c.primary
        }
    }

    PermitCard {
        id: permit
        c: thread.c
        ask: thread.ask
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: box.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: visible ? 10 : 0
        onAnswered: (allow, chosen) => thread.answered(allow, chosen)
        onLeave: thread.leave()
        onToField: thread.focusField()
    }
    Rectangle {
        id: box
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
        height: Math.max(46, field.contentHeight + 26) + (pastes.visible ? pastes.height + 10 : 0) + editNote.room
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
        // A picture file dropped on the field goes with the message; another file is the page's (a task's attachment)
        DropArea {
            anchors.fill: parent
            keys: ["text/uri-list"]
            onEntered: d => { if (!d.urls.some(u => /\.(png|jpe?g|gif|webp|svg|bmp)$/i.test(u.toString()))) d.accepted = false }
            onDropped: d => {
                const paths = d.urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, "")))
                                    .filter(p => p.startsWith("/"))
                if (pastes.drop(paths)) { d.acceptProposedAction(); field.forceActiveFocus() }
            }
        }
        PasteBox {
            id: pastes
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 12
            c: thread.c
            toast: thread.toast
            where: thread.pasteWhere
            onPasted: thread.pasted()
        }
        // What ⏎ does with the words while a queued message is being changed (#4052)
        Text {
            id: editNote
            readonly property int room: visible ? height + 6 : 0
            visible: thread.editing !== ""
            anchors.left: parent.left; anchors.right: parent.right
            anchors.top: parent.top; anchors.topMargin: 11
            anchors.leftMargin: 16; anchors.rightMargin: 14
            elide: Text.ElideRight
            text: thread.editGone ? "Taken by the session already · ⏎ sends this as a new message · Esc cancels"
                                  : "Editing your queued message · ⏎ saves it in its place · Esc cancels"
            font.family: thread.c.font; font.pixelSize: Theme.size.small
            color: thread.editGone ? thread.c.dim : thread.c.accent
        }
        TextEdit {
            id: field
            anchors.left: parent.left; anchors.right: sendGlyph.left
            anchors.top: parent.top; anchors.topMargin: 13 + editNote.room
            anchors.leftMargin: 16; anchors.rightMargin: 10
            wrapMode: TextEdit.Wrap
            font.family: thread.c.font; font.pixelSize: Theme.size.text
            color: thread.c.title
            selectionColor: thread.c.textSel; selectedTextColor: thread.c.textSelText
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
                if (e.key === Qt.Key_Escape && thread.editing) { thread.stopEditing(); field.text = ""; e.accepted = true; return }
                if (e.key === Qt.Key_Escape) { field.focus = false; thread.leave(); e.accepted = true; return }
                if (e.key === Qt.Key_Up && !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
                        && thread.editQueued()) { e.accepted = true; return }
                // ⌘V: the clipboard's picture under the field, or its text as before
                // (none to keep it with, a task page being left: only text)
                if (pastes.isPaste(e) && thread.pasteWhere.length) { pastes.paste(field); e.accepted = true; return }
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    // Not while Allow / Deny waits (#4056): nothing is sent, what is written stays. A question's
                    // card is answered by what is written (shell.qml send), so ⏎ sends then
                    if (thread.ask && thread.ask.tool !== "AskUserQuestion") {
                        if (thread.toast) thread.toast.show("Allow or Deny first: ⏎ sends once Claude's card is answered")
                    }
                    else thread.submit()
                    e.accepted = true
                }
            }
        }
        Text {
            id: sendGlyph
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: field.verticalCenter
            text: Icons.g("arrow-up")
            font.family: Icons.familyMedium; font.pixelSize: 16
            color: field.text.trim() || pastes.files.length || thread.editing ? thread.c.primary : thread.c.faint
            TapHandler { onTapped: thread.submit() }
        }
    }
    // A right click on a link: Open Link, Copy URL (#4085)
    AppLinkMenu { id: linkMenu; c: thread.c; onCopied: if (thread.toast) thread.toast.show("Copied") }
}
