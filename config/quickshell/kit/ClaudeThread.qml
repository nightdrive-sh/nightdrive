import QtQuick
import Quickshell
import qs

// A Claude session's conversation and the field under it, the kit's (#4117): Tasks' task page and project manager
// (its Thread.qml, PmPane), Story's Claude. Your prompts, Claude's replies, its tool calls folded into one faint line
// per run of them: "3 steps · Bash, Read", a click opens them (Jari #3885), the newest at the bottom; Working as the
// last line while a turn runs; what the turn waits to be allowed or asks over the field (ClaudePermit). What you write
// comes out as send(text): the app sends it to the session (Tasks: tasks say, tasks pm say, tasks chat say). A picture
// pasted (⌘V) or a file dropped on the field goes with it (ClaudePaste, #3937, #4172), as a thumbnail or a file chip
// under the field until then and in your line after: only with pasteCli and pasteWhere, which are Tasks'.
// An app gives it its own reply and another session's message (reply, fromReply: Components whose item takes text,
// linkMenu, and from): Tasks' add the done card and the session's heading; without them a reply is the kit's
// ClaudeReply, whose refs make an app's own names links (openRef). What the app added in it (tasks chat added) is a
// card there (ClaudeItemCard: itemLook, openItem). Each row of the conversation is a ClaudeSaid.
Rectangle {
    id: thread
    required property var c
    property var lines: []            // lib/pending.py's lines: {role, kind (text, tool), text, pending, from, status}
    property string kind: ""          // the session's state, as the app names it
    property bool hasSession: false
    property bool loading: false      // its lines being read the first time: a turning mark, not the empty pane's words
    // Its turn runs (#4005): Working, turning, as the thread's last line, under what Claude has said so far
    property bool working: false
    property string title: "Claude"
    // What the empty pane says (AppEmpty): its first line, and what to do next under it
    property string emptyTitle: hasSession ? "The session has said nothing yet." : "No session yet."
    property string emptyText: ""
    property bool emptyWorking: working   // Working under the empty pane's words
    property alias emptyExtra: extraSlot.data   // an app's own under them (Tasks: Show terminal)
    property string hint: hasSession ? "Message Claude…" : "Message Claude: starts the session…"
    signal send(string text)
    // A button under the empty pane's words that starts the session without a line written (the PM's Start, #3961);
    // "": none
    property string startLabel: ""
    property string startKey: ""      // its key, as a cap in the button (#4039): "▷ Start [S]"
    property bool starting: false
    signal start()
    property var toast: null
    property var pasteCli: null       // ClaudePaste.cli: Tasks' Cli
    property var pasteWhere: []       // where a pasted picture is kept (ClaudePaste.where): the task's, the project's
    signal pasted()
    signal leave()                    // Esc in the field
    property bool upLeaves: false     // ↑ in the empty field, with no card or queued line to go to, leaves it too (#5397)
    // ⌘Z (back) or ⇧⌘Z in the empty field with nothing of its own to undo, for an app whose window has an undo (Home's,
    // #5070): a TextEdit takes the keys whether or not it can, so the window's Shortcut never had them
    property bool undoes: false
    signal undoAsked(bool back)
    property var ask: null            // what the turn waits to be allowed (ClaudePermit)
    signal answered(var allow, var chosen, string request)   // chosen: a question's answers; request: the ask's id (ClaudePermit)
    // A line of yours on its way (pending: sent, queued, failed; lib/pending.py, ClaudeOutbox, #3926): a failed one's
    // Retry and Discard
    signal retry(var line)
    signal discard(var line)
    property Component reply: plainReply      // Claude's reply: its item gets text and linkMenu
    property Component fromReply: plainReply  // another session's message (transcript.said_line's from): text, from
    property var refs: null           // ClaudeReply.refs, for the kit's own reply and your lines
    property var refTip: null         // ClaudeReply.refTip: a ref's tip (id => its words), the same in both
    property var refDone: null        // ClaudeReply.refDone: refs are pills, one done with a check; a question's too (#6371)
    signal openRef(string id)
    // What the app added in the conversation, a card where it happened (ClaudeItemCard, #5469): how one looks now,
    // ref => {name, facts, picture, glyph} or null once it is gone; a click on one, openItem(ref)
    property var itemLook: null
    signal openItem(string ref)
    // The tasks it added (tasks_add) as cards too, opening Tasks at the task; Tasks' own thread draws them itself
    property bool taskCards: true
    function openTask(ref) {
        const n = String(ref).replace(/^#/, "")
        // The repo's own command (every app is plugins/<id>/app), as AppPrintJobs' nightdrive
        if (/^[0-9]+$/.test(n)) Quickshell.execDetached([Quickshell.shellDir + "/../../tasks/bin/tasks", "task", n])
    }
    property bool refsOnly: false     // ClaudeReply's: no link but refs, in your lines and a question too, and no files named
    property alias over: overSlot.data     // an app's own between the thread and the field (Mail: what Claude proposes, #5133)
    property alias draft: field.text  // what is written, kept over a reload (ViewKeep, #4011)
    // The field has the keys, and where its cursor is: kept over a reload too (#4176). focus, not activeFocus, so a
    // window that loses the desktop's focus (as the old one does as a reload replaces it) still says so
    readonly property bool typing: field.focus
    property alias cursor: field.cursorPosition
    // The keys are in the conversation, its field or its card's buttons; and something written or pasted waits to be
    // sent. An app whose window narrows to one side keeps the conversation in sight by these (Tasks, #6339)
    readonly property bool inUse: typing || permit.hasKeys
    readonly property bool unsent: field.length > 0 || pastes.files.length > 0
    function focusField() { field.forceActiveFocus() }
    // ⌘End and the ↓ button (ClaudeToEnd, #4948): back to the newest line, following it again; atEnd: there already
    function toEnd() { list.follow.glideToNewest() }
    readonly property bool atEnd: list.follow.on
    property bool takesDrops: true      // false: a panel lies over it, so a drop there isn't its (Tasks, #6349)
    // Text dropped on the thread goes in where the cursor is, a space before it after a word, and the keys go there
    // (its own drop place below; Tasks' PM pane takes a drop anywhere on it, #4290)
    function insertText(text) {
        const at = field.cursorPosition
        const gap = at > 0 && !/\s/.test(field.text.charAt(at - 1)) ? " " : ""
        field.insert(at, gap + text)
        field.forceActiveFocus()
    }
    // Files dropped go with the message, kept as a paste is (ClaudePaste); false without a place to keep them
    function takeFiles(paths) {
        if (!pasteCli || !pasteWhere.length || !pastes.drop(paths)) return false
        field.forceActiveFocus()
        return true
    }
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
    // ↓ ↑ j k from a task's page while Claude asks (#5392): the keys to the card's first button; false when none waits
    function focusCard() { return permit.takeKeys() }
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
    // What is written stays with its thread (#4764, ClaudeDrafts): a queued line being changed isn't a draft, it is in
    // the queue still. allDrafts and keepDrafts: every thread's, kept over a reload (Tasks' ViewKeep)
    onWhereChanged: { if (editing) { stopEditing(); field.text = "" } opened = ({}); keeper.moveTo(where) }
    readonly property var allDrafts: keeper.all
    function keepDrafts(all) { keeper.keep(all, where) }
    function addDrafts(saved) { keeper.add(saved) }     // the last window's, from the disk (AppDraft)
    ClaudeDrafts { id: keeper; field: field; pastes: pastes }
    property var outbox: null         // its ClaudeOutbox, which tells what failed: ClaudeFailed gives it back (#4773)
    ClaudeFailed { thread: thread; target: thread.outbox; field: field; pastes: pastes; keeper: keeper; card: permit }
    function queuedAt(text, before) {
        for (let i = (before < 0 ? lines.length : before) - 1; i >= 0; i--) {
            const l = lines[i]
            if (l.role === "user" && l.kind === "text" && l.pending === "queued" && !l.from && (text === null || (l.whole || l.text) === text))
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
        editing = lines[i].whole || lines[i].text      // all of it, where the thread shows it cut (#6111)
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
    property var opened: ({})          // by key, so another thread's (where) starts with none open (#4775)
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
        textFormat: Text.PlainText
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
        boundsBehavior: Flickable.StopAtBounds
        // A conversation that fits doesn't scroll: laid out from the bottom, the touchpad's scroll would pull it to
        // the top and the view put it back, a jump each time
        interactive: contentHeight > height
        // No dragging with the mouse: a press and drag selects text (in a message, or from its blank side) instead of
        // moving the thread. The wheel, the touchpad (TouchScroll) and a finger on a touch screen still scroll (#3998).
        acceptedButtons: Qt.NoButton
        TouchScroll { id: touch; view: list; enabled: list.contentHeight > list.height }
        // At the newest until you scroll away from it, whatever changes: the field, a row, a new line (#4637)
        readonly property ClaudeFollow follow: ClaudeFollow { view: list; touch: touch }

        // A new line is a row inserted, never a new model: a new model (a JS array, as it was) put the view back at
        // the newest, so while a session worked and you read back (to copy a block, #4150) each line it wrote threw
        // you to the end. Inserted, the rows in sight stay where they are; at the newest, the view shows what comes.
        // keys: one element per row, the newest first, n its place in rows (oldest first), which a new line doesn't
        // change; a row's content (a run of steps growing, a pending line arrived) follows rows without a new element.
        // Another thread (where) starts over at its newest.
        property var rows: []
        property string shownWhere: ""
        model: ListModel { id: keys }
        function relist() {
            const next = thread.grouped(thread.lines)
            const was = keys.count
            follow.before()
            if (shownWhere !== thread.where) {
                shownWhere = thread.where
                keys.clear()
                rows = next
                keys.append(next.map((_, i) => ({ n: next.length - 1 - i })))
                follow.toNewest()
                return
            }
            if (next.length < was) keys.remove(0, was - next.length)     // gone from the newest end first
            rows = next
            for (let n = was; n < next.length; n++) keys.insert(0, { n: n })
            follow.hold()
        }
        Component.onCompleted: relist()
        Connections {
            target: thread
            function onLinesChanged() { list.relist() }
            function onWhereChanged() { list.relist() }
        }

        delegate: ClaudeSaid { pane: thread; view: list; menu: linkMenu }
    }
    // Working while the turn runs (#4005): the thread's last line, under the list rather than in it, so it stays in
    // sight as the newest line does (a ListView header there sat below the view's end), and before the first word
    Item {
        id: workingSlot
        anchors.left: list.left; anchors.right: list.right
        anchors.bottom: overSlot.top; anchors.bottomMargin: 22     // 10 more over the field (Jari, #3885)
        height: thread.working && thread.lines.length ? threadWorking.height + 14 : 0
        ClaudeWorking { id: threadWorking; c: thread.c; visible: parent.height > 0; anchors.bottom: parent.bottom }
    }
    Column {
        id: overSlot
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: permit.top
        anchors.leftMargin: 14; anchors.rightMargin: 14
    }
    ClaudeToEnd {
        c: thread.c
        follow: list.follow
        anchors.horizontalCenter: list.horizontalCenter
        anchors.bottom: list.bottom; anchors.bottomMargin: 10
        onClicked: thread.toEnd()
    }
    ClaudeLoading { anchors.centerIn: list; c: thread.c; loading: thread.lines.length ? !list.follow.drawn : thread.loading }
    AppEmpty {
        anchors.centerIn: list
        visible: thread.lines.length === 0 && !thread.loading
        room: list.width - 40
        c: thread.c
        title: thread.emptyTitle
        text: thread.emptyText
        Item { width: 1; height: 8; visible: startButton.visible || extraSlot.implicitHeight > 0 }
        Column {
            id: extraSlot
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 8
        }
        // This one's before it has said a word, or an app's (a terminal's session at work, #3994): Working under the card
        Item { width: 1; height: 14; visible: emptyWorking.visible }
        ClaudeWorking {
            id: emptyWorking
            anchors.horizontalCenter: parent.horizontalCenter
            c: thread.c
            visible: thread.emptyWorking
        }
        AppButton {
            id: startButton
            anchors.horizontalCenter: parent.horizontalCenter
            visible: thread.startLabel !== "" && !thread.hasSession
            c: thread.c
            strong: true
            large: true                    // a page's size: its label and glyph read better at the pane's middle (Jari, #4039)
            // While it starts, the loading indicator in the play glyph's place: a turning play read as broken (#4293)
            glyph: thread.starting ? "loader-circle" : "play"
            cap: thread.startKey
            label: thread.startLabel
            busy: thread.starting
            onClicked: if (!thread.starting) thread.start()
        }
    }

    ClaudePermit {
        id: permit
        c: thread.c
        ask: thread.ask
        bodyMax: thread.height * 0.4        // shown all, a long input leaves the thread room above it (#4705)
        // At most the pane's room between its title and the field (#5678), less what stands over the card; then it
        // scrolls. Never under 80, in a pane too low for both
        maxHeight: Math.max(80, box.y - 10 - (head.y + head.height + list.anchors.topMargin)
                                - (overSlot.height + workingSlot.height + workingSlot.anchors.bottomMargin))
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: box.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: visible ? 10 : 0
        onAnswered: (allow, chosen, request) => thread.answered(allow, chosen, request)
        refsOnly: thread.refsOnly
        refs: thread.refs
        refDone: thread.refDone
        onOpenRef: id => thread.openRef(id)
        onLeave: thread.leave()
        onToField: thread.focusField()
    }
    Rectangle {
        id: box
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
        height: Math.max(46, fieldView.height + 26) + (pastes.visible ? pastes.height + 10 : 0) + editNote.room
        radius: 12
        color: thread.c.solid
        border.width: fileDrop.containsDrag ? 2 : 1
        border.color: fileDrop.containsDrag || textDrop.containsDrag ? thread.c.primary
                    : field.activeFocus ? Qt.rgba(thread.c.primary.r, thread.c.primary.g, thread.c.primary.b, 0.6) : thread.c.divider
        // The whole box is the field's: a click anywhere in it puts the keys there, at the end of what is written
        // (the text itself is one line high, a small target)
        HoverHandler { cursorShape: Qt.IBeamCursor }
        TapHandler {
            onTapped: if (!field.activeFocus) { field.forceActiveFocus(); field.cursorPosition = field.length }
        }
        // Text dropped on the field goes in where the cursor is, as a terminal pastes it: a mail dragged from Mail's
        // list is the line Claude reads it by (Mail's refs.js, #3611), so it can be asked about here too (#4274)
        DropArea {
            id: textDrop
            anchors.fill: parent
            enabled: thread.takesDrops
            onEntered: d => { if (!d.hasText || d.hasUrls || field.readOnly) d.accepted = false }
            onDropped: d => {
                if (!d.hasText || d.hasUrls || !d.text) return
                d.acceptProposedAction()
                thread.insertText(d.text)
            }
        }
        ClaudePaste {
            id: pastes
            cli: thread.pasteCli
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
            textFormat: Text.PlainText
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
        ClaudeFieldScroll {
            id: fieldView
            field: field
            maxHeight: Math.max(60, thread.height * 0.4)      // the conversation keeps the larger part of the pane
            anchors.left: parent.left; anchors.right: sendGlyph.left
            anchors.top: parent.top; anchors.topMargin: 13 + editNote.room
            anchors.leftMargin: 16; anchors.rightMargin: 4
            TextEdit {
                id: field
                textFormat: TextEdit.PlainText
                width: fieldView.width
                wrapMode: TextEdit.Wrap
                font.family: thread.c.font; font.pixelSize: Theme.size.text
                color: thread.c.title
                selectionColor: thread.c.textSel; selectedTextColor: thread.c.textSelText
                Text {
                    width: field.width
                    elide: Text.ElideRight          // a hint naming a long subject (Forge's "Ask about …", #5465)
                    textFormat: Text.PlainText
                    visible: !field.text && !field.activeFocus
                    // A question waiting: what is written answers it (the app's send)
                    text: thread.ask && thread.ask.tool === "AskUserQuestion" ? "Or write your answer…" : thread.hint
                    font: field.font
                    color: thread.c.faint
                }
                // ⏎ sends, ⇧⏎ a new line
                Keys.onPressed: e => {
                    const back = e.matches(StandardKey.Undo)
                    if (thread.undoes && field.length === 0 && (back ? !field.canUndo : e.matches(StandardKey.Redo) && !field.canRedo)) {
                        thread.undoAsked(back); e.accepted = true; return
                    }
                    if (TextKeys.key(e, field)) return
                    // ⌘End: the conversation to its newest line (#4948); the cursor's end of the text is End, ⌘⇧End selects
                    if (e.key === Qt.Key_End && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) && !(e.modifiers & Qt.ShiftModifier)) {
                        thread.toEnd(); e.accepted = true; return
                    }
                    // ⌘C with nothing selected here copies what is selected in the thread (AppSelection, #3936)
                    if (field.selectedText === "" && AppSelection.isCopy(e) && AppSelection.copy()) { e.accepted = true; return }
                    if (e.key === Qt.Key_Escape && thread.editing) { thread.stopEditing(); field.text = ""; e.accepted = true; return }
                    // ← in an empty field leaves it as Esc does (#4355): there is no cursor to move, and h or ← is how
                    // the keys go back everywhere else. With text, or while editing a queued line, ← only moves the cursor
                    const bare = !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
                    if (e.key === Qt.Key_Escape || (e.key === Qt.Key_Left && bare && field.length === 0 && !thread.editing)) {
                        field.focus = false; thread.leave(); e.accepted = true; return
                    }
                    if (e.key === Qt.Key_Up && !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
                            && thread.editQueued()) { e.accepted = true; return }
                    // ↑ in the empty field while Claude's card waits: back to its last button (#5392), as ↓ came here
                    if (e.key === Qt.Key_Up && bare && field.length === 0 && !thread.editing && permit.takeKeys(true)) {
                        e.accepted = true; return
                    }
                    // Tasks' Project Manager (#5397): ↓ past the list's last task came here, so ↑ goes back to it
                    if (e.key === Qt.Key_Up && bare && field.length === 0 && !thread.editing && thread.upLeaves) {
                        field.focus = false; thread.leave(); e.accepted = true; return
                    }
                    // ⌘V: the clipboard's picture under the field, or its text as before
                    // (none to keep it with, a task page being left: only text)
                    if (pastes.isPaste(e) && thread.pasteWhere.length && thread.pasteCli) { pastes.paste(field); e.accepted = true; return }
                    if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                        // Not while Allow / Deny waits (#4056): nothing is sent, what is written stays. A question's
                        // card is answered by what is written (the app's send), so ⏎ sends then
                        if (thread.ask && thread.ask.tool !== "AskUserQuestion") {
                            if (thread.toast) thread.toast.show("Allow or Deny first: ⏎ sends once Claude's card is answered")
                        }
                        else thread.submit()
                        e.accepted = true
                    }
                }
            }
        }
        // The arrow's middle where the bare glyph's was, 22 px in from the edge (#5186)
        AppSendButton {
            id: sendGlyph
            c: thread.c
            anchors.right: parent.right; anchors.rightMargin: 8
            anchors.verticalCenter: fieldView.verticalCenter
            ready: !!(field.text.trim() || pastes.files.length || thread.editing)
            onClicked: thread.submit()
        }
        ClaudeDropHint { anchors.fill: parent; anchors.margins: 2; c: thread.c; visible: fileDrop.containsDrag }
    }
    // Files dropped anywhere on the pane go with the message (#4172, #4954); over everything else, so a page's own
    // drop under the thread doesn't take them
    ClaudeFileDrop { id: fileDrop; anchors.fill: parent; thread: thread; c: thread.c }
    // A right click on a link: Open Link, Copy URL (#4085); on an app's own ref, a copy of it (#4148)
    AppLinkMenu { id: linkMenu; c: thread.c; openLink: link => { if (!thread.refsOnly) Qt.openUrlExternally(link) }; onCopied: what => { if (thread.toast) thread.toast.show(what ? "Copied " + what : "Copied") } }
    // The kit's reply, when the app gives none of its own
    Component {
        id: plainReply
        ClaudeReply {
            c: thread.c
            refs: thread.refs
            refTip: thread.refTip
            refDone: thread.refDone
            refsOnly: thread.refsOnly
            onOpenRef: id => thread.openRef(id)
        }
    }
}
