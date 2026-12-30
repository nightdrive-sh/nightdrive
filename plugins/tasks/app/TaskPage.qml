import QtQuick
import qs
import qs.kit
import "Status.js" as Status
import "FileUrl.js" as FileUrl
import "Kinds.js" as Kinds
import "PlainLine.js" as PlainLine

// A task's own page (PLAN.md › The window): back to the list, the buttons, its title, number (a click copies it) and
// what its session is doing; under them the user's steps, the note and the tasks inside it (NoteView) beside Claude's conversation
// (Thread). Do task (Continue, Go to session), Ask (Create plan and the questions, AskMenu) and Done are shell.qml's.
Item {
    id: page
    required property var c
    property var task: ({})
    property var st: ({ kind: "", last: "", address: "" })
    property var inner: []
    property var states: ({})
    property var tasks: []             // the window's, for the thread's done cards (#4091)
    property double tasksAt: 0         // when their read began (AddedCard, #5913)
    property var lines: []
    property bool loading: false        // the thread's first read not come yet (#4911)
    property var outbox: null          // TaskTalk's: its thread learns what failed (#4773)
    property string backTo: ""
    property bool backShown: true      // a task's own window (TaskWindow) has none until a task inside is opened there
    property var look: ({})           // its project's icon and colour (ProjectTag, #3882)
    property var toast: null
    property string startKind: ""        // "plan" or "do" while that run of this task starts (TaskRuns)
    property var trial: []             // what its worktree has to try (Try, #3913): [{id, kind, label, ready}]
    readonly property Item tryAnchor: bar.tryItem
    property bool picksAccount: false   // several Claude accounts and no session yet (#3895)
    property string account: ""
    readonly property Item accountAnchor: bar.accountItem
    signal pickAccount()
    signal back()
    signal copyNumber()            // the number chip (NumberChip)
    signal work()          // Do task, Continue, Go to session or Stop, by the state
    signal terminal()      // the session in a terminal of its own
    property var outside: null     // a session outside Tasks working on it (Status.outside, #3994)
    signal showOutside()           // its terminal brought forward
    signal tryIt()         // its worktree's change, tried beside the live desktop (t)
    signal land(string repo)   // its branch landed, waiting no longer (#4066); repo: which, when it has several (#4212)
    property bool landing: false   // its Land runs: the button turns
    signal ask()           // Ask's questions to Claude about it (a, AskMenu)
    signal permit(var allow, var chosen, string request)   // Allow or Deny what the turn waits for, or a question's answers
    signal toggleDone()
    signal seen()                  // Seen (#4941): a reply or a broken turn out of Needs you, the task as it is
    property string now: ""        // cli.py's "YYYY-MM-DDTHH:MM", for Seen's button (Status.seeable)
    signal tickStep(int k, bool on)    // a step of the user's own ticked or opened again (UserSteps, #4205)
    signal runStep(int k)              // its command run, ticked on success (UserSteps, #4492)
    signal openNumber(int n)
    signal stopWaiting()           // Waiting for #N's Don't wait: Ready now, or as its session says (#4369)
    signal openTask(var task)
    signal copyInner(var task)     // a task inside's number chip (InnerList, #4335)
    signal doInner(var task)       // a task inside's Do task, without opening it (InnerList, #4461); a thread card's (#4481)
    signal undoAdded(var sids)     // the thread's card of tasks its session added: Undo (AddedCard, #4481)
    signal addInside()
    readonly property bool dragging: note.dragging      // a task inside is dragged: the reads wait (Reads.held)
    signal moveInside(var task, var where, var failed)   // a task inside dragged to another place (InnerList)
    signal send(string text)
    signal edit(string old, string text)   // a queued message changed in its place (Thread, #4052)
    signal retry(var line)         // a line of yours that didn't go: again, or put away (Thread, #3926)
    signal discard(var line)
    signal leaveField()            // Esc in the message field: the keys go back to the window
    signal pickDue(Item anchor)    // DuePopup under the due
    signal pickPriority(Item anchor)   // the priority's menu under it
    signal pickKind(Item anchor)       // the type's (KindMenu, #3898)
    signal later()                 // as the notification's Later
    signal noteWritten(string id, string text)     // the note saved: shown so until the window's next read
    signal noteLeft(string id, string before, string text)     // written in and left: the files named in it (#5003)

    // The note is written in where it shows (NoteView's NoteWrite, #5003), saving by itself. writing: the keys are in
    // it, so the window's own keys wait
    readonly property alias noteWrite: note.noteWrite
    readonly property bool writing: noteWrite.focused
    // e: the keys into the note
    function editNote() {
        if (!task.id) return
        pane = 0
        noteWrite.write()
    }

    // Space: a long note whole, or its first lines again (NoteView, #4086); on a narrow page the note comes forward
    function toggleNote() {
        if (writing) return
        pane = 0
        note.toggleMore()
    }

    // ⇧Tab (#5159): from the note, the message field or the page itself over to the other side, the keys going into
    // it (the note's text or the message field), so ⇧Tab ⇧Tab is back where it was. On a wide page, where both show,
    // the keys move between them all the same
    readonly property bool messaging: thread.typing
    function swapPane() {
        if (!task.id) return
        if (!thread.typing && (writing || pane === 0)) focusMessage()
        else editNote()
    }
    // m: the keys into the message field, on the conversation's side of a narrow page
    function focusMessage() { pane = 1; thread.focusField() }
    // ↑ in the empty field, over IPC (TasksIpc.editQueued): the queued message's words, "" when none
    function editQueued() { focusMessage(); return thread.editQueued() ? thread.editing : "" }
    // →: Claude's question card if one waits, else the message field (#3947)
    function focusForward() { pane = 1; thread.focusForward() }
    // ⌘J, as every app's Claude beside its work (#5131): where the note and Claude take turns, a switch to Claude with
    // the keys in its field, and again back to the note (#5591). True when the keys should go back to the page; a wide
    // page, both showing, has nothing to switch
    function turnClaude() {
        if (!task.id || wide) return false
        if (pane === 1) { pane = 0; return true }
        focusMessage()
        return false
    }
    // ⌘End: the conversation to its newest line (ClaudeThread.toEnd, #4948), on its side of a narrow page
    function threadToEnd() { pane = 1; thread.toEnd() }
    function letGo(scenePoint) { thread.letGo(scenePoint); noteWrite.letGo(scenePoint) }
    // The keys among the tasks inside (PageKeys, #4165): did is InnerList's openPicked, letGo or startPicked. On a narrow
    // page the note comes forward for them. False when it did nothing: the key is then the page's own
    function amongInner(did) {
        if (!note.innerList[did]()) return false
        pane = 0
        return true
    }
    // ↓ ↑ j k. While Claude asks they go to its card's buttons first (#5392): the question is what the task waits for. Not
    // Allow and Deny's card, which only → reaches: a stray j and then Space (the note's key) would allow the tool call
    function step(d) {
        if (thread.ask && thread.ask.tool === "AskUserQuestion") {
            pane = 1
            if (thread.focusCard()) return true
        }
        if (!note.innerList.pickBy(d)) return false
        pane = 0
        return true
    }

    // A narrow page: Back, Ask and Done keep their glyphs alone, the heading sits closer to the bar, and the note and the
    // conversation take turns (a switch) instead of squeezing each other
    readonly property bool narrow: width < 620
    // The heading says what the session is doing, except Working: that is the thread's last line (#4005)
    // Waiting for #N has a line of its own under the heading, with its chips (#4369)
    readonly property bool headStatus: st.kind !== "" && st.kind !== "working" && st.kind !== "waits"
    // Set, not bound: as the page narrows, the side in use is picked while both still show, so the field never hides in
    // between and loses the keys (#6339)
    property bool wide: false
    onWidthChanged: fit()
    Component.onCompleted: fit()
    function fit() {
        const w = width >= 980
        if (wide && !w) pane = sideInUse()
        wide = w
    }
    // The side a page that narrows stays on: where the keys are, else Claude's when a message is written and not sent.
    // By the focus inside the window, not whether it is active: the window that opened beside it has the keyboard
    function sideInUse() { return thread.inUse ? 1 : noteWrite.typing ? 0 : thread.unsent ? 1 : 0 }
    // Wide: the task's number, title, state and note in the left column, Claude's conversation in the right one
    // The page's sides as the list's (TaskList: its heading at pad + 16, New task as far from the right), so opening a
    // task doesn't shift the edges (Jari, #3881)
    readonly property int side: c.pad + 16
    readonly property Item dueItem: duePick     // where w's menu (DueMenu) hangs from
    readonly property Item kindItem: kindPick   // and b's (KindMenu)
    readonly property Item askItem: bar.askItem   // and a's (AskMenu)
    // The number's line without the status, from the parts' own widths, not the line's, which wraps and which the status
    // would change. Note/Claude takes its right end when not wide and the parts leave it room there, else it has a line
    // of its own under the heading (#4648); the status goes on the number's line only when it fits too
    readonly property real metaUsed: [numChip, projectText, duePick, priorityPick, kindPick].filter(i => i.visible)
                                         .reduce((w, i) => w + i.width + 12, 0)
    readonly property bool panesBeside: metaUsed - 12 + 4 + panes.width <= head.width     // 4: a Pick has 8 more inside
    readonly property real metaRoom: head.width - (panes.visible && panesBeside ? panes.width + 16 : 0)
    readonly property bool statusFits: metaUsed + statusInRow.implicitWidth <= metaRoom
    // Half and half, the 36 px between them taken out first (Jari, #3885; the note's side was 52 %)
    readonly property real leftWidth: (width - 2 * side - 36) / 2
    property int pane: 0                    // narrow: 0 the note, 1 Claude
    readonly property bool attaching: note.attachments.busy
    property alias draft: thread.draft      // ViewKeep (#4011)
    // Every task's message and note written and not yet sent or saved, kept over a reload (ViewKeep, TaskWindow) and
    // put back with keepDrafts(): the messages' are the thread's (ClaudeThread.drafts), the notes' the page's (#4764):
    // a note's with a conflict left unsettled, as the others save by themselves
    readonly property var drafts: ({ messages: thread.allDrafts, notes: noteDrafts })
    function keepDrafts(k) {
        thread.keepDrafts((k || {}).messages || {})
        noteDrafts = (k || {}).notes || {}
    }
    // What only this window has, for the disk (ViewKeep, #5048): the messages, and the notes with a conflict, the open
    // one's too (other notes save by themselves); and the last window's put back beside what is here by now
    readonly property var unsaved: {
        const notes = Object.assign({}, noteDrafts), open = shownId ? noteWrite.draft() : null
        if (open) notes[shownId] = open
        return Object.keys(notes).length || Object.keys(thread.allDrafts).length ? { messages: thread.allDrafts, notes: notes } : null
    }
    function addDrafts(k) {
        thread.addDrafts(k.messages)
        for (const id in k.notes || {}) {
            const n = k.notes[id]
            if (id !== shownId && !noteDrafts[id]) { const d = Object.assign({}, noteDrafts); d[id] = n; noteDrafts = d }
            else if (id === shownId && !noteWrite.dirty) noteWrite.resume(n.text, n.base, n.text.length, false)
            else noteWrite.keepAside(id, n.text)        // another one is being written: a task of its own inside
        }
    }
    // Which field has the keys (the message's, the note's or none), its cursor, and the note being written: a reload
    // put the page back without them, and what was typed next went to the list's keys (#4176)
    readonly property var field: ({
        where: noteWrite.typing ? "note" : thread.typing ? "message" : "",
        cursor: thread.cursor,
        note: noteWrite.dirty ? noteWrite.text : null,
        noteFrom: noteWrite.dirty ? noteWrite.base : "",
        noteCursor: noteWrite.cursor
    })
    function resumeField(f) {
        if (!f || !task.id) return
        if (typeof f.note === "string") noteWrite.resume(f.note, f.noteFrom, f.noteCursor, f.where === "note")
        else if (f.where === "note") { noteWrite.editor.moveTo(f.noteCursor || 0); noteWrite.editor.focusText() }
        if (f.where === "message") focusMessage()
        thread.cursor = Math.max(0, Math.min(f.cursor || 0, thread.draft.length))
    }
    // Another task opened (a #N, a chip, Back, the sidebar, IPC): what was written in the note saves by itself, and one
    // with a conflict left unsettled stays with its task in noteDrafts (#4764), to be settled once it is back
    onTaskChanged: if (task.id !== shownId) {
        const d = Object.assign({}, noteDrafts)
        const left = noteWrite.draft()
        if (shownId && left) d[shownId] = left
        shownId = task.id || ""; pane = 0
        const mine = d[shownId] || null
        delete d[shownId]
        noteDrafts = d
        // A draft kept by a window from before #5003 has the note it started from as original
        noteWrite.show(task, mine ? { text: mine.text, base: mine.base !== undefined ? mine.base : mine.original || "" } : null)
    }
    property string shownId: ""
    property var noteDrafts: ({})           // task id => { text, base }: other tasks' notes left with a conflict
    // The window going (a task's own window closed): the open note saved, and the conflicts left with other tasks each
    // kept in a task inside theirs, as no one is left to settle them
    function closeNotes() {
        noteWrite.flush(true)
        for (const id in noteDrafts) noteWrite.keepAside(id, noteDrafts[id].text)
        noteDrafts = ({})
    }

    // Back (or the logo) and the buttons
    TaskPageBar {
        id: bar
        page: page
        anchors.left: parent.left; anchors.right: parent.right
        y: page.c.top - 8
    }

    // The heading
    Column {
        id: head
        x: page.side
        anchors.top: bar.bottom; anchors.topMargin: page.narrow ? 18 : 26
        width: page.wide ? page.leftWidth : parent.width - 2 * page.side
        spacing: 12
        Text {
            width: parent.width
            text: page.task.title || ""
            wrapMode: Text.Wrap
            font.family: page.c.font
            // The kit's page heading at every width (21 in a compact window, as Notes' and Mail's): it was 6 px less on a
            // narrow page, 15, the size of a row's title, and no longer read as the page's (#5161). A long one wraps
            font.pixelSize: page.c.titleSize
            maximumLineCount: page.wide ? 6 : 4
            elide: Text.ElideRight
            font.weight: Theme.weight.demibold
            font.letterSpacing: -0.4
            lineHeight: 1.1
            color: page.c.title
        }
        // The number, project and due under the title (#3875; was over it)
        // What doesn't fit goes on the next line (#4648). A Flow puts its parts at their line's top, so they are all as
        // high as the number's chip, their words in the middle
        Flow {
            id: metaRow
            width: parent.width
            spacing: 12
            NumberChip {
                id: numChip
                c: page.c
                big: true
                number: page.task.number || 0
                onCopy: page.copyNumber()
            }
            // The project, then the due and the priority, each a target of its own (Jari, #3881): the due opens a
            // compact month with the time under it (DuePopup), the priority a menu of three; w is still the whole panel
            // Not when the page was opened from that project: the sidebar and Back say it already (Jari, #3881)
            ProjectTag {
                id: projectText
                c: page.c
                visible: page.task.list !== page.backTo && name !== ""
                height: numChip.implicitHeight
                name: page.task.list || ""
                look: page.look
            }
            Pick {
                id: duePick
                visible: !!page.task.due_label || !page.task.done
                // A repeating task's rule after its day (#4181): "Fri 1.1. · Monthly on the 1st"
                label: (page.task.due_label || "Add a due") + (page.task.repeat && !page.task.done ? " · " + page.task.repeat_label : "")
                // Today in the theme's colour, as late is in red (Jari, #3885)
                tint: page.task.overdue ? page.c.danger : /^Today/.test(page.task.due_label || "") ? page.c.primary
                    : page.task.due_label ? page.c.dim : page.c.faint
                onPicked: page.pickDue(duePick)
            }
            Pick {
                id: priorityPick
                visible: page.task.priority === "high" || page.task.priority === "low" || !page.task.done
                label: page.task.priority === "high" ? "High priority" : page.task.priority === "low" ? "Low priority" : "Priority"
                tint: page.task.priority === "high" ? page.c.accent : page.task.priority === "low" ? page.c.dim : page.c.faint
                onPicked: page.pickPriority(priorityPick)
            }
            // Its type (#3898): bug, feature or idea in its tint, or a quiet Type to give it one
            Pick {
                id: kindPick
                visible: !!page.task.kind || !page.task.done
                label: Kinds.label(page.task.kind || "") || "Type"
                tint: page.task.kind ? Kinds.tint(page.c, page.task.kind) : page.c.faint
                onPicked: page.pickKind(kindPick)
            }
            // What its session is doing, on the same line when it fits beside Note/Claude (Jari, #3885), else on its own
            Row {
                id: statusInRow
                visible: page.headStatus && page.statusFits
                height: numChip.implicitHeight
                spacing: 8
                StatusMark { c: page.c; kind: page.st.kind; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: Status.labelWith(page.st)
                    font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                    color: page.st.kind === "asking" ? page.c.danger : page.st.kind === "permission" ? page.c.warning
                         : page.st.kind === "closed" || page.st.kind === "background" ? page.c.dim : page.c.primary
                }
            }
        }
        Row {
            visible: page.headStatus && !page.statusFits
            spacing: 8
            StatusMark { c: page.c; kind: page.st.kind; anchors.verticalCenter: parent.verticalCenter }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Status.labelWith(page.st)
                font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                color: page.st.kind === "asking" ? page.c.danger : page.st.kind === "permission" ? page.c.warning
                     : page.st.kind === "closed" || page.st.kind === "background" ? page.c.dim : page.c.primary
            }
        }
        // One of the line's targets: its own ground under the pointer, so it reads as a thing to click apart from its
        // neighbours
        component Pick: Rectangle {
            id: pick
            property string label
            property color tint
            signal picked()
            width: pickText.implicitWidth + 16; height: numChip.implicitHeight
            transform: Translate { x: pick.x === 0 ? -8 : 0 }      // first on a wrapped line: its words at the page's edge
            radius: 6
            color: pickHover.hovered ? page.c.hover : "transparent"
            Text {
                id: pickText
                anchors.centerIn: parent
                text: pick.label
                font.family: page.c.font; font.pixelSize: Theme.size.body
                color: pickHover.hovered && pick.tint === page.c.faint ? page.c.text : pick.tint
            }
            HoverHandler { id: pickHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: pick.picked() }
        }
        // Why it waits for you, as a session said (track.py): the decision or the yes it needs. Said by another
        // task's session (waiting_by, #3904), the question is in that one's thread: a link there in place of the label
        Row {
            visible: !!page.task.waiting && !page.task.done
            width: parent.width
            spacing: 10
            Text {
                id: waitsLabel
                readonly property int by: page.task.waiting_by || 0
                text: by ? "Asks in #" + by + " →" : "Waits for you"
                font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                font.underline: by > 0 && waitsHover.hovered
                color: page.c.primary
                HoverHandler { id: waitsHover; enabled: waitsLabel.by > 0; cursorShape: Qt.PointingHandCursor }
                TapHandler { enabled: waitsLabel.by > 0; onTapped: page.openNumber(waitsLabel.by) }
            }
            Text {
                width: parent.width - waitsLabel.width - parent.spacing
                text: PlainLine.line(page.task.waiting)
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.family: page.c.font; font.pixelSize: Theme.size.body
                color: page.c.dim
            }
        }
        // The tasks it waits for before its check (#4369, lib/waits_for.py), each a chip to open; Don't wait drops them,
        // so a ready one is in Review at once. Its row says it too, where Review was
        Row {
            readonly property var numbers: page.task.done ? [] : Status.waitsFor(page.task)
            visible: numbers.length > 0
            spacing: 12
            WaitsFor {
                anchors.verticalCenter: parent.verticalCenter
                c: page.c
                numbers: parent.numbers
                onOpen: n => page.openNumber(n)
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Don't wait"
                font.family: page.c.font; font.pixelSize: Theme.size.body
                font.underline: dontWait.hovered
                color: dontWait.hovered ? page.c.text : page.c.dim
                HoverHandler { id: dontWait; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: page.stopWaiting() }
            }
        }
        // What Claude runs in the background (#6345), during a turn too: the state above only counts it
        BackgroundWork { c: page.c; width: parent.width; works: page.task.done ? [] : page.st.background || [] }
        // Note/Claude's line when the number's has no room for it (panes, below)
        Item {
            id: panesLine
            visible: panes.visible && !page.panesBeside
            width: parent.width; height: panes.height
        }
    }

    // Not wide: the note and the conversation take turns, the switch at the right of the number's line (Jari, #3881),
    // or under the heading, from its left edge, when the line is full (#4648)
    AppSegments {
        id: panes
        visible: !page.wide
        c: page.c
        x: page.panesBeside ? parent.width - page.side - width : page.side
        y: head.y + (page.panesBeside ? metaRow.y + (metaRow.height - height) / 2 : panesLine.y)
        options: [{ label: "Note", glyph: "notebook-text", tip: "The note", keys: "⇧Tab" },
                  { label: "Claude", glyph: "message-circle", tip: "Claude's conversation", keys: "⇧Tab" }]
        current: page.pane
        tipAlign: page.panesBeside ? "right" : "left"     // at the page's right edge its tip would go past it
        onPicked: i => page.pane = i
    }
    // The note beside the conversation
    NoteView {
        id: note
        c: page.c
        toast: page.toast
        task: page.task
        inner: page.inner
        states: page.states
        tasks: page.tasks
        x: page.side
        visible: page.wide || page.pane === 0
        anchors.top: head.bottom; anchors.topMargin: page.wide ? 30 : 24
        width: page.wide ? page.leftWidth : parent.width - 2 * page.side
        height: parent.height - y - 24
        onOpenNumber: n => page.openNumber(n)
        onOpenTask: t => page.openTask(t)
        onCopyNumber: t => page.copyInner(t)
        onAddInside: page.addInside()
        onDoInner: t => page.doInner(t)
        onMoveInside: (t, where, failed) => page.moveInside(t, where, failed)
        onLeaveNote: page.leaveField()
        onNoteWritten: (id, text) => page.noteWritten(id, text)
        onNoteLeft: (id, before, text) => page.noteLeft(id, before, text)
        onSwapPane: page.swapPane()
        onTickStep: (k, on) => page.tickStep(k, on)
        onRunStep: k => page.runStep(k)
    }
    Thread {
        id: thread
        c: page.c
        lines: page.lines
        loading: page.loading
        tasks: page.tasks
        tasksAt: page.tasksAt
        own: page.task.number || 0
        kind: page.st.kind
        working: page.st.kind === "working"
        hasSession: !!page.task.session
        reopens: !!page.task.done
        askedIn: page.task.waiting && !page.task.done ? page.task.waiting_by || 0 : 0
        outside: page.outside
        onShowOutside: page.showOutside()
        visible: page.wide || page.pane === 1
        x: page.wide ? note.x + note.width + 36 : note.x
        y: page.wide ? head.y : note.y          // wide: its own column from the top, beside the task's details
        width: page.wide ? parent.width - x - page.side : note.width
        height: parent.height - y - 24
        onSend: text => page.send(text)
        onEdit: (old, text) => page.edit(old, text)
        where: page.task.id || ""
        outbox: page.outbox
        // A picture pasted here is the task's attachment (lib/paste.py, #3937): the note's side shows it too
        toast: page.toast
        pasteWhere: page.task.id ? ["--task", page.task.id] : []
        onPasted: note.attachments.read()
        onRetry: line => page.retry(line)
        onDiscard: line => page.discard(line)
        onOpenNumber: n => page.openNumber(n)
        onDoNumber: n => { const t = page.tasks.find(x => x.number === n); if (t) page.doInner(t) }
        onUndoAdded: sids => page.undoAdded(sids)
        onLeave: page.leaveField()
        ask: page.st.ask || null
        onAnswered: (allow, chosen, request) => page.permit(allow, chosen, request)
    }

    // Files dropped from Files (or another file manager) on the note's side are attached to the task (#3894). The
    // note's side shows them, so a narrow page turns to it. Claude's side is the thread's own (ClaudeFileDrop): they go
    // with the message there, and only that side lights up (#4954: this area over the whole page took them all). A
    // narrow page showing Claude is all conversation, so the thread takes them anywhere (#4436); without a place to
    // keep them there, this area does, and attaches them. dropFiles is IPC's "page" drop (TasksIpc).
    readonly property bool dropToClaude: !page.wide && page.pane === 1 && !!thread.pasteCli && thread.pasteWhere.length > 0
    // ⌘V on the page, out of its fields (#5570): the clipboard's files or picture attached, the note's side shown
    function pasteFiles() {
        if (!page.task.id) return
        page.pane = 0
        note.attachments.paste(null)
    }
    function dropFiles(paths) {
        if (!paths.length) return false
        if (page.dropToClaude && thread.takeFiles(paths)) return true
        page.pane = 0
        note.attachments.attach(paths)
        return true
    }
    DropArea {
        id: drop
        objectName: "pageDrop"          // tests find it by name
        anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom
        // Wide: up to the middle of the gap before the thread's column
        width: page.wide ? thread.x - 18 : parent.width
        enabled: !!page.task.id && !page.dropToClaude
        keys: ["text/uri-list"]
        // Only files are attached: a web link dragged here would show "Drop to attach" and then do nothing
        onEntered: drag => { if (!FileUrl.paths(FileUrl.dropped(drag)).length) drag.accepted = false }
        onDropped: e => {
            const paths = FileUrl.paths(FileUrl.dropped(e))
            if (!paths.length) return
            e.acceptProposedAction()
            page.pane = 0
            note.attachments.attach(paths)
        }
    }
    Rectangle {
        visible: drop.containsDrag
        anchors.fill: drop; anchors.margins: 8
        radius: 12
        color: Qt.rgba(page.c.primary.r, page.c.primary.g, page.c.primary.b, 0.08)
        border.color: page.c.primary; border.width: 2
        Text {
            anchors.centerIn: parent
            text: "Drop to attach to " + (page.task.number ? "#" + page.task.number : "the task")
            font.family: page.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.medium
            color: page.c.primary
        }
    }
}
