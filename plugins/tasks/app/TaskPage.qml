import QtQuick
import qs
import qs.kit
import "Status.js" as Status
import "Kinds.js" as Kinds

// A task's own page (PLAN.md › The window): back to the list, the buttons, its title, number (a click copies it) and
// what its session is doing; under them the note and the tasks inside it (NoteView) beside Claude's conversation
// (Thread). Do task (Continue, Go to session), Ask (Create plan and the questions, AskMenu) and Done are shell.qml's.
Item {
    id: page
    required property var c
    property var task: ({})
    property var st: ({ kind: "", last: "", address: "" })
    property var inner: []
    property var states: ({})
    property var tasks: []             // the window's, for the thread's done cards (#4091)
    property var lines: []
    property string backTo: ""
    property bool backShown: true      // a task's own window (TaskWindow) has none until a task inside is opened there
    property var look: ({})           // its project's icon and colour (ProjectTag, #3882)
    property var toast: null
    property string startKind: ""        // "plan" or "do" while that run of this task starts (TaskRuns)
    property var trial: []             // what its worktree has to try (Try, #3913): [{id, kind, label, ready}]
    readonly property Item tryAnchor: tryButton
    property bool picksAccount: false   // several Claude accounts and no session yet (#3895)
    property string account: ""
    readonly property Item accountAnchor: accountButton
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
    signal permit(bool allow, var chosen)   // Allow or Deny what the turn waits for, or a question's answers
    signal toggleDone()
    signal toggleBox(int k)
    signal tickStep(int k, bool on)    // a step of the user's own ticked or opened again (UserSteps, #4205)
    signal runStep(int k)              // its command run, ticked on success (UserSteps, #4492)
    signal openNumber(int n)
    signal stopWaiting()           // Waiting for #N's Don't wait: Ready now, or as its session says (#4369)
    signal openTask(var task)
    signal copyInner(var task)     // a task inside's number chip (InnerList, #4335)
    signal doInner(var task)       // a task inside's Do task, without opening it (InnerList, #4461); a thread card's (#4481)
    signal undoAdded(var sids)     // the thread's card of tasks its session added: Undo (AddedCard, #4481)
    signal addInside()
    signal moveInside(var task, var where)   // a task inside dragged to another place (InnerList)
    signal send(string text)
    signal edit(string old, string text)   // a queued message changed in its place (Thread, #4052)
    signal retry(var line)         // a line of yours that didn't go: again, or put away (Thread, #3926)
    signal discard(var line)
    signal leaveField()            // Esc in the message field: the keys go back to the window
    signal editDue()               // DuePanel: the due and priority
    signal pickDue(Item anchor)    // DuePopup under the due
    signal pickPriority(Item anchor)   // the priority's menu under it
    signal pickKind(Item anchor)       // the type's (KindMenu, #3898)
    signal later()                 // as the notification's Later
    signal saveNote(string text)

    // The note being written (NoteEdit, #3874) in the place of NoteView; shell.qml's save answers with noteSaved
    property bool editing: false
    function editNote() {
        if (!task.id) return
        pane = 0
        editing = true
        noteEdit.start(task.note || "")
    }
    function noteSaved(ok) {
        noteEdit.busy = false
        if (ok) { editing = false; leaveField() }
    }

    // Space: a long note whole, or its first lines again (NoteView, #4086); on a narrow page the note comes forward
    function toggleNote() {
        if (editing) return
        pane = 0
        note.toggleMore()
    }

    // m: the keys into the message field, on the conversation's side of a narrow page
    function focusMessage() { pane = 1; thread.focusField() }
    // ↑ in the empty field, over IPC (TasksIpc.editQueued): the queued message's words, "" when none
    function editQueued() { focusMessage(); return thread.editQueued() ? thread.editing : "" }
    // →: Claude's question card if one waits, else the message field (#3947)
    function focusForward() { pane = 1; thread.focusForward() }
    function letGo(scenePoint) { thread.letGo(scenePoint) }
    // ↓ ↑ j k among the tasks inside, ⏎ → l o open the picked one (InnerList.key, #4165); on a narrow page the note
    // comes forward for them. False when e isn't one of those keys, for the page's own
    function innerKey(e) {
        if (editing || !note.innerList.key(e)) return false
        pane = 0
        return true
    }

    // Starting a run (#4004): the pressed button's own glyph becomes the list's working mark and turns in its place,
    // on Spin's shared clock, until the button is Stop. Not a mark beside it (#3925): the row of buttons stayed
    // put only if nothing came or went. Held at least 800 ms, so a quick start doesn't flicker.
    property string shownStart: ""
    onStartKindChanged: if (startKind) { shownStart = startKind; holdStart.restart() } else if (!holdStart.running) shownStart = ""
    Timer { id: holdStart; interval: 800; onTriggered: if (!page.startKind) page.shownStart = "" }
    readonly property string turning: st.running ? "" : shownStart
    // Counted in Spin.users once at most, as StatusMark's marks are, so the clock runs only while it turns
    property bool spinCounted: false
    function countSpin(on) { if (on !== spinCounted) { spinCounted = on; Spin.users += on ? 1 : -1 } }
    onTurningChanged: countSpin(turning !== "")
    Component.onDestruction: countSpin(false)
    // A turn running inside Tasks: Stop; a terminal showing the session: Go to session
    readonly property string workLabel: st.running ? "Stop" : st.address ? "Go to session" : task.session ? "Continue" : "Do task"
    // A narrow page: Back, Ask and Done keep their glyphs alone, the heading is smaller, and the note and the
    // conversation take turns (a switch) instead of squeezing each other
    readonly property bool narrow: width < 620
    // The heading says what the session is doing, except Working: that is the thread's last line (#4005)
    // Waiting for #N has a line of its own under the heading, with its chips (#4369)
    readonly property bool headStatus: st.kind !== "" && st.kind !== "working" && st.kind !== "waits"
    readonly property bool wide: width >= 980
    // The bar's buttons with their labels don't fit beside Back (its chevron and a few letters, 160 px): they show
    // their glyphs alone, the main one (Stop, Do task) excepted, rather than lying over Back (Jari, #4438). From each
    // button's fullWidth, its width with the label, so dropping the labels doesn't undo the measure
    readonly property bool crowded: {
        if (narrow) return false
        let sum = 0, n = 0
        for (const b of barButtons.children)
            if (b.visible && b.fullWidth !== undefined) { sum += b.fullWidth; n++ }
        return sum + Math.max(0, n - 1) * barButtons.spacing > width - 2 * side - 160
    }
    // Wide: the task's number, title, state and note in the left column, Claude's conversation in the right one
    // The page's sides as the list's (TaskList: its heading at pad + 16, New task as far from the right), so opening a
    // task doesn't shift the edges (Jari, #3881)
    readonly property int side: c.pad + 16
    readonly property Item dueItem: duePick     // where w's menu (DueMenu) hangs from
    readonly property Item kindItem: kindPick   // and b's (KindMenu)
    readonly property Item askItem: askButton   // and a's (AskMenu)
    // The number's line without the status, and the room it has (Note/Claude takes its right end when not wide): the
    // status goes on that line only when it fits (the parts' own widths, not the line's, which the status would change)
    readonly property real metaUsed: [numChip, projectText, duePick, priorityPick, kindPick].filter(i => i.visible)
                                         .reduce((w, i) => w + i.width + 12, 0)
    readonly property real metaRoom: head.width - (panes.visible ? panes.width + 16 : 0)
    readonly property bool statusFits: metaUsed + statusInRow.implicitWidth <= metaRoom
    // Half and half, the 36 px between them taken out first (Jari, #3885; the note's side was 52 %)
    readonly property real leftWidth: (width - 2 * side - 36) / 2
    property int pane: 0                    // narrow: 0 the note, 1 Claude
    readonly property bool attaching: note.attachments.busy
    property alias draft: thread.draft      // ViewKeep (#4011)
    // Which field has the keys (the message's, the note's or none), its cursor, and the note being written: a reload
    // put the page back without them, and what was typed next went to the list's keys (#4176)
    readonly property var field: ({
        where: editing && noteEdit.typing ? "note" : thread.typing ? "message" : "",
        cursor: thread.cursor,
        note: editing ? noteEdit.text : null,
        noteFrom: editing ? noteEdit.original : "",
        noteCursor: editing ? noteEdit.cursor : 0
    })
    function resumeField(f) {
        if (!f || !task.id) return
        if (typeof f.note === "string") {
            editNote()
            noteEdit.original = f.noteFrom
            noteEdit.resume(f.note, f.noteCursor, f.where === "note")
        }
        if (f.where === "message") focusMessage()
        thread.cursor = Math.max(0, Math.min(f.cursor || 0, thread.draft.length))
    }
    onTaskChanged: if (task.id !== shownId) { shownId = task.id || ""; pane = 0; editing = false }
    property string shownId: ""

    // The bar: back on the left, the buttons on the right
    AppButton {
        large: true
        id: backButton
        visible: page.backShown
        c: page.c
        x: page.side - (label ? 15 : 10); y: page.c.top - 8      // its glyph over the title's first letter
        quiet: true
        glyph: "chevron-left"
        glyphSize: label ? 15 : 22       // alone in a small window, the chevron is the whole button: bigger (Jari, #3881)
        label: page.narrow ? "" : page.backTo
        // Up to the buttons on the right, 12 px short of them: a long project name ends in an ellipsis rather than
        // lying under Stop (#4438)
        maxWidth: Math.max(implicitHeight, barButtons.x - x - 12)
        onClicked: page.back()
    }
    // A task's own window has no sidebar to say whose it is: the logo in Back's place, as big as the sidebar's (#4636).
    // Only where the buttons leave it room: it takes none from them
    AppTitle {
        visible: !page.backShown && x + width + 16 <= barButtons.x
        c: page.c
        text: "Tasks"; pixelSize: 19
        x: page.side
        anchors.verticalCenter: backButton.verticalCenter
    }
    Row {
        id: barButtons
        anchors.right: parent.right; anchors.rightMargin: page.side
        anchors.verticalCenter: backButton.verticalCenter
        spacing: 10
        // The Claude account Do task and Ask's Create plan start the session on (#3895), with more than one
        AppButton {
            id: accountButton
            large: true
            compact: page.crowded
            visible: page.picksAccount && !page.task.done
            c: page.c
            quiet: true
            glyph: "bot"
            label: page.narrow ? "" : page.account
            tip: "Claude account: " + page.account
            onClicked: page.pickAccount()
        }
        AppButton {
            large: true
            c: page.c
            strong: page.st.kind !== "land" && page.st.kind !== "plan"     // then Land, or Accept plan, is what the page leads to (#4066, #4121)
            quiet: !strong
            glyph: page.turning === "do" ? "loader-circle" : page.st.running ? "square" : page.st.address ? "square-arrow-out-up-right" : "play"
            glyphRotation: page.turning === "do" ? Spin.angle : 0
            label: page.workLabel
            enabled: !page.task.done || !!page.st.running
            onClicked: page.work()
        }
        // What the window doesn't do: the session in a terminal (T), once it has one and no turn runs here
        AppButton {
            large: true
            compact: page.crowded
            visible: !!page.task.session && !page.st.address
            c: page.c
            quiet: true
            glyph: "square-terminal"
            label: page.narrow || !page.wide ? "" : "Terminal"
            enabled: !page.st.running
            onClicked: page.terminal()
        }
        // Ask (#3918): Create plan first (#3980: it was a button of its own here), then ready questions to Claude
        // about it, answered in the thread without starting the work. A plan starting turns its glyph (#4004)
        AppButton {
            id: askButton
            large: true
            compact: page.crowded
            visible: !page.task.done
            c: page.c
            quiet: true
            glyph: page.turning === "plan" ? "loader-circle" : "message-circle-question"
            glyphRotation: page.turning === "plan" ? Spin.angle : 0
            label: page.narrow ? "" : "Ask"
            enabled: !page.st.running && !page.st.address
            onClicked: page.ask()
        }
        // Later, as the notification's: an hour on, or tomorrow for a day without a time (z). Before Try and Land, so the waiting task's Try, Land and Done sit together at the end (#4123)
        AppButton {
            large: true
            compact: page.crowded
            visible: !page.task.done
            c: page.c
            quiet: true
            glyph: "alarm-clock"
            label: page.wide ? "Later" : ""
            onClicked: page.later()
        }
        // Try (#3913): the change in its worktree, before it lands: the app's second window, a terminal there
        AppButton {
            id: tryButton
            large: true
            compact: page.crowded
            visible: page.trial.length > 0
            c: page.c
            quiet: true
            glyph: "flask-conical"
            label: page.narrow ? "" : "Try"
            tip: "Try the change beside the live one"
            keys: "t"
            onClicked: page.tryIt()
        }
        // Land (#4066): while its worktree's branch has commits waiting to land, for as long as it takes (the run ends
        // without asking). Strong once its session has ended: what the page leads to then. The word is the project's
        // One per repo whose branch waits (#4212); Ctrl L is the first's. The word without its repo (" · dotfiles"), which
        // took half the bar with two of them (Jari, #4438): the tip names it
        Repeater {
            model: page.task.done ? [] : Status.lands(page.task)
            AppButton {
                required property var modelData
                required property int index
                large: true
                compact: page.crowded
                c: page.c
                strong: page.st.kind === "land"
                quiet: !strong
                busy: page.landing
                glyph: page.landing ? "loader-circle" : "git-merge"
                readonly property string word: {
                    const w = modelData.land_word || "Land", tail = " · " + (modelData.repo || "")
                    return modelData.repo && w.endsWith(tail) ? w.slice(0, -tail.length) : w
                }
                label: page.narrow ? "" : word
                tip: (page.narrow || page.crowded ? word + (modelData.repo ? " · " + modelData.repo : "") + ": "
                                  : modelData.repo ? modelData.repo + ": " : "") + (modelData.to_land || 0)
                     + ((modelData.to_land || 0) === 1 ? " commit" : " commits") + " to land; then it is in Review"
                keys: index === 0 ? "Ctrl L" : ""
                enabled: !page.st.running
                onClicked: page.land(modelData.repo || "")
            }
        }
        AppButton {
            large: true
            compact: page.crowded
            c: page.c
            // Claude said it is done (#4054): Done is what the page leads to, your check's tick. A plan ready (#4121)
            // has Accept plan in its place: the task stays open as an effort, whose Done comes back here
            readonly property bool plan: page.st.kind === "plan" && !page.task.done
            strong: page.st.kind === "ready" || plan
            quiet: !strong
            glyph: page.task.done ? "rotate-ccw" : plan ? "list-checks" : "check"
            label: page.narrow ? "" : page.task.done ? "Open again" : plan ? "Accept plan" : "Done"
            tip: plan ? "Keep it open until its tasks inside are done" : page.task.done ? "Open it again" : "Mark it done"
            keys: "Ctrl D"
            onClicked: page.toggleDone()
        }
    }

    // The heading
    Column {
        id: head
        x: page.side
        anchors.top: backButton.bottom; anchors.topMargin: page.narrow ? 18 : 26
        width: page.wide ? page.leftWidth : parent.width - 2 * page.side
        spacing: 12
        Text {
            width: parent.width
            text: page.task.title || ""
            wrapMode: Text.Wrap
            font.family: page.c.font
            font.pixelSize: page.narrow ? page.c.titleSize - 6 : page.c.titleSize
            maximumLineCount: page.wide ? 6 : 3
            elide: Text.ElideRight
            font.weight: Theme.weight.demibold
            font.letterSpacing: -0.4
            lineHeight: 1.1
            color: page.c.title
        }
        // The number, project and due under the title (#3875; was over it)
        Row {
            id: metaRow
            spacing: 12
            NumberChip {
                id: numChip
                c: page.c
                big: true
                number: page.task.number || 0
                onCopy: page.copyNumber()
                anchors.verticalCenter: parent.verticalCenter
            }
            // The project, then the due and the priority, each a target of its own (Jari, #3881): the due opens a
            // compact month with the time under it (DuePopup), the priority a menu of three; w is still the whole panel
            // Not when the page was opened from that project: the sidebar and Back say it already (Jari, #3881)
            ProjectTag {
                id: projectText
                c: page.c
                visible: page.task.list !== page.backTo && name !== ""
                anchors.verticalCenter: parent.verticalCenter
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
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                StatusMark { c: page.c; kind: page.st.kind; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: Status.labelWith(page.st)
                    font.family: page.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                    color: page.st.kind === "asking" ? page.c.danger : page.st.kind === "permission" ? page.c.warning
                         : page.st.kind === "closed" ? page.c.dim : page.c.primary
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
                     : page.st.kind === "closed" ? page.c.dim : page.c.primary
            }
        }
        // One of the line's targets: its own ground under the pointer, so it reads as a thing to click apart from its
        // neighbours
        component Pick: Rectangle {
            id: pick
            property string label
            property color tint
            signal picked()
            anchors.verticalCenter: parent ? parent.verticalCenter : undefined
            width: pickText.implicitWidth + 16; height: pickText.implicitHeight + 8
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
                text: page.task.waiting || ""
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
        // What the user does themselves before its Done (lib/steps.py, #4205): commands to copy, boxes to tick
        UserSteps {
            width: parent.width
            c: page.c
            steps: page.task.steps || []
            done: !!page.task.done
            onTick: (k, on) => page.tickStep(k, on)
            onRun: k => page.runStep(k)
        }
    }

    // Not wide: the note and the conversation take turns, the switch at the right of the number's line (Jari, #3881)
    AppSegments {
        id: panes
        visible: !page.wide
        c: page.c
        anchors.right: parent.right; anchors.rightMargin: page.side
        y: head.y + metaRow.y + (metaRow.height - height) / 2
        options: [{ label: "Note", glyph: "notebook-text" }, { label: "Claude", glyph: "message-circle" }]
        current: page.pane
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
        visible: (page.wide || page.pane === 0) && !page.editing
        anchors.top: head.bottom; anchors.topMargin: page.wide ? 30 : 24
        width: page.wide ? page.leftWidth : parent.width - 2 * page.side
        height: parent.height - y - 24
        onToggleBox: k => page.toggleBox(k)
        onOpenNumber: n => page.openNumber(n)
        onOpenTask: t => page.openTask(t)
        onCopyNumber: t => page.copyInner(t)
        onAddInside: page.addInside()
        onDoInner: t => page.doInner(t)
        onMoveInside: (t, where) => page.moveInside(t, where)
        onEditNote: page.editNote()
    }
    NoteEdit {
        id: noteEdit
        c: page.c
        visible: page.editing && (page.wide || page.pane === 0)
        x: note.x; y: note.y
        width: note.width; height: note.height
        onSave: text => page.saveNote(text)
        onCancel: { page.editing = false; page.leaveField() }
    }
    Thread {
        id: thread
        c: page.c
        lines: page.lines
        tasks: page.tasks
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
        onAnswered: (allow, chosen) => page.permit(allow, chosen)
    }

    // Files dropped from Files (or another file manager) anywhere on the page are attached to the task (#3894). The
    // note's side shows them, so a narrow page turns to it. A narrow page showing Claude is all conversation, so
    // there they go with the message, as on the field of a wide one (#4436); without a place to keep them, attached.
    readonly property bool dropToClaude: !page.wide && page.pane === 1 && !!thread.pasteCli && thread.pasteWhere.length > 0
    function dropFiles(paths) {
        if (!paths.length) return false
        if (page.dropToClaude && thread.takeFiles(paths)) return true
        page.pane = 0
        note.attachments.attach(paths)
        return true
    }
    DropArea {
        id: drop
        anchors.fill: parent
        enabled: !!page.task.id
        keys: ["text/uri-list"]
        onDropped: e => {
            const paths = e.urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, "")))
                                .filter(p => p.startsWith("/"))
            if (page.dropFiles(paths)) e.acceptProposedAction()
        }
    }
    Rectangle {
        visible: drop.containsDrag
        anchors.fill: parent; anchors.margins: 8
        radius: 12
        color: Qt.rgba(page.c.primary.r, page.c.primary.g, page.c.primary.b, 0.08)
        border.color: page.c.primary; border.width: 2
        Text {
            anchors.centerIn: parent
            text: page.dropToClaude ? "Drop into the message to Claude"
                : "Drop to attach to " + (page.task.number ? "#" + page.task.number : "the task")
            font.family: page.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.medium
            color: page.c.primary
        }
    }
}
