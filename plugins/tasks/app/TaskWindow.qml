import QtQuick
import Quickshell
import qs
import qs.kit
import "Status.js" as Status
import "kit/SharedKeys.js" as Shared
import "NoteKeys.js" as NoteKeys

// A task in a window of its own (#4051): a double click on its row, ⇧O, `tasks window N`. Its page as the main window
// shows it (TaskPage), with the page's keys; Esc or ⌘W closes it. The tasks, their states and the sessions are the
// main window's (main), which goes on reading them while one of these is open, even hidden. For its page's helpers
// (the conversation, the runs, the changes and their ⌘Z, the menus) this window is their `app`, as shell.qml's window
// is theirs, so what it shows and does leaves the main window where it was. A task inside it opens here too; Back
// (or Esc) returns to the one before. shell.qml's openWindow makes one, or brings forward the one already open.
FloatingWindow {
    id: tw
    AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
    required property var main
    property string openId: ""
    property var trail: []                  // the tasks opened here before this one, for Back
    title: openTask ? "#" + openTask.number + " " + openTask.title : "Task"
    implicitWidth: 1000
    implicitHeight: 760
    // Floats at its own size as it opens (as Mail's message window): a fixed size is what Hyprland floats; freed after,
    // so it can be resized from its edges (#3592)
    property bool opening: true
    minimumSize: opening ? Qt.size(implicitWidth, implicitHeight) : Qt.size(420, 320)
    maximumSize: opening ? Qt.size(implicitWidth, implicitHeight) : Qt.size(16777215, 16777215)
    Timer { running: true; interval: 400; onTriggered: tw.opening = false }
    color: c.bg
    visible: true
    onClosed: end()
    onVisibleChanged: if (!visible) end()
    // Closed, it stays out of sight until its commands have returned (#4642): destroyed at once, a Done that closes the
    // window, or a Land, was killed on its way, and the main window never heard of it
    property bool ended: false
    readonly property bool busy: cli.busy || taskPage.attaching || taskPage.noteWrite.busy   // the note's save too
    function end() { if (!ended) { ended = true; taskPage.closeNotes(); visible = false; ending() } leave() }
    // Its message not sent goes on in the main window's page of the task (#5048), as do one that didn't go and a task
    // being typed. Not its note: closeNotes() has put a conflict's text in a task of its own
    property bool handed: false
    function leave() {
        if (!ended || busy || handed) return
        handed = true                       // once: a close signals twice, and destroy() comes later
        if (unsaved) main.takeUnsaved(Object.assign({}, unsaved, { page: { messages: taskPage.drafts.messages, notes: {} } }))
        left()
        destroy()
    }
    readonly property var unsaved: taskPage.unsaved || talk.outbox.unsent || taskEdits.unadded
        ? { page: taskPage.unsaved, sending: talk.outbox.unsent, newTasks: taskEdits.unadded } : null
    signal left()                           // its commands have returned and the main window has what it had unsent
    onBusyChanged: Qt.callLater(leave)      // after the command's own then(), which may start another
    signal ending()                         // TaskWindows lets go of it
    // Kept over a reload, which closes it (ViewKeep via TaskWindows, #4176): its task, the ones before it, what is
    // written and where the keys are; resume() puts them back in the window opened again
    readonly property var kept: ({ id: openId, trail: trail, drafts: taskPage.drafts, field: taskPage.field,
                             sending: talk.outbox.unsent, newTasks: taskEdits.unadded })
    signal fronted()                        // it came to the front (ViewKeep's front)
    readonly property bool inFront: keyRoot.Window.active
    onInFrontChanged: if (inFront) fronted()
    function resume(k) {
        trail = (k.trail || []).filter(id => tasks.some(t => t.id === id))
        taskPage.keepDrafts(k.drafts)
        talk.outbox.restore(k.sending)
        taskEdits.addAgain(k.newTasks)
        if (!k.drafts && k.draft) taskPage.draft = k.draft      // kept by a Tasks before #4764
        Qt.callLater(() => taskPage.resumeField(k.field))
    }
    Component.onDestruction: if (!ended) ending()

    Look { id: c; compact: tw.width < 900 }
    // Dictation with no field in use (#4221): its task's Claude, when it has a session. The main window's AppDictation
    // answers the IPC and asks this one while this window is in front
    AppDictation {
        id: dictationSpot
        pick: () => {
            if (ask.visible || doneAsk.visible || askNew.shown || duePanel.visible || duePopup.shown || dueMenu.shown
                || priorityMenu.shown || kindMenu.shown || !tw.openTask || !tw.openTask.session) return ""
            taskPage.focusMessage(); return "task"
        }
    }
    readonly property var dictation: dictationSpot
    readonly property QtObject look: c

    // What the helpers read of their `app` (TaskTalk, TaskRuns, TaskEdits, UndoSteps, AskMenu, KindMenu, DuePanel)
    readonly property var tasks: main.tasks
    readonly property var states: main.states
    readonly property string now: main.now        // Seen asks whether the task is in Needs you (Status.seeable, #4941)
    readonly property var sessions: main.sessions
    readonly property var looks: main.looks
    readonly property string today: main.today
    readonly property string helper: main.helper
    function dueLeaves(ts) { main.dueLeaves(ts) }      // the main window's list stays put (#4939)
    readonly property var openTask: tasks.find(t => t.id === openId) || null
    // Its project, for New task's due (NewTask.due) inside it
    readonly property var view: openTask ? { kind: "list", id: openTask.list_id, name: openTask.list } : ({})
    property var lines: []
    property int current: 0                 // KindMenu's filter sets it; nothing here filters
    readonly property var marks: QtObject { readonly property int count: 0; readonly property var tasks: []; function clear() {} }
    readonly property var inbox: main.inbox
    readonly property var mover: main.mover             // a move inside holds the main window's reads
    readonly property bool dragging: taskPage.dragging
    readonly property var work: taskRuns
    function load() { main.load() }
    function patchTasks(to) { return main.patchTasks(to) }
    function settled(shown, ok) { main.settled(shown, ok) }
    function started() { main.started(); readThread() }
    function pollRuns() { main.pollRuns() }
    function keepList(id) { main.keepList(id) }
    // A project's folder asked for, and Ask's Edit…, are the main window's: it is shown for them
    function askFolder(listId, name, then, why) { main.visible = true; main.askFolder(listId, name, then, why) }
    function editAsk(row) { main.visible = true; main.editAsk(row) }
    function open(t) {
        if (!t || t.id === openId) return
        if (openId) trail = trail.concat([openId])
        openId = t.id
    }
    function openNumber(n) {
        const t = tasks.find(x => x.number === n)
        if (t) open(t); else toast.show("No task #" + n + " here.")
    }
    function back() {
        if (!trail.length) { tw.visible = false; return }
        openId = trail[trail.length - 1]
        trail = trail.slice(0, -1)
    }
    function keysBack() {
        const f = keyRoot.Window.activeFocusItem
        if (f && f !== keyRoot) f.focus = false
        keyRoot.forceActiveFocus()
    }

    // Trashed (TaskEdits empties openId), or gone from the files (another computer, a terminal): the window closes
    onOpenTaskChanged: if (!openTask && (!openId || main.opened)) Qt.callLater(() => { if (!tw.openTask) tw.visible = false })
    property string readingId: ""      // its first read not come yet: a turning mark (#4911), as the main window's
    onOpenIdChanged: { lines = main.threadCache.get(openId) || []; readingId = main.threadCache.get(openId) ? "" : openId; taskRuns.trial = []; Qt.callLater(readThread); Qt.callLater(taskRuns.readTrial); Qt.callLater(taskRuns.readAccount) }

    Cli { id: cli }
    Cli { id: threadCli }
    function readThread() {
        const t = openTask
        if (!t || !t.session) { readingId = ""; return }
        threadCli.run(["thread", "--json", t.id], d => {
            if (d) { talk.outbox.seen(t.id, d.thread); main.threadCache.keep(t.id, d.thread) }
            if (readingId === t.id) readingId = ""
            if (d && openTask && openTask.id === t.id && JSON.stringify(d.thread) !== JSON.stringify(lines)) lines = d.thread
        })
    }
    // While its session works or asks (Status.threadLive, #4769), and once more as it stops
    readonly property bool threadLive: tw.openTask !== null && Status.threadLive(tw.states[tw.openTask.id])
    onThreadLiveChanged: if (!threadLive && !tw.ended) Qt.callLater(readThread)
    readonly property string threadTurn: tw.openTask ? Status.turnMark(tw.states[tw.openTask.id]) : ""   // as Reads'
    onThreadTurnChanged: if (!tw.ended) Qt.callLater(readThread)
    Timer { interval: 3000; repeat: true; running: !tw.ended && tw.threadLive; onTriggered: tw.readThread() }
    // A turn's end, read by the main window: the conversation and what there is to try, read here too
    Connections { target: tw.main; enabled: !tw.ended; function onRunsChanged() { tw.readThread(); taskRuns.readTrial() } }

    // A reply read in front marks it, as on the main window's page (#3920)
    readonly property bool unreadOpen: openTask !== null && keyRoot.Window.active && Status.unread(openTask, states[openTask.id] || {})
    onUnreadOpenChanged: if (unreadOpen) Qt.callLater(markSeen)
    property string marking: ""
    function markSeen() {
        const t = openTask
        if (!unreadOpen || marking === t.id) return
        marking = t.id
        cli.run(["seen", "--json", "--last=" + ((states[t.id] || {}).last || ""), t.id], d => { marking = ""; if (d) load() })
    }

    UndoSteps { id: undoSteps; app: tw; cli: cli; toast: toast }
    TaskEdits { id: taskEdits; app: tw; cli: cli; toast: toast; undos: undoSteps; ask: ask; askNew: askNew; confirm: doneAsk }
    CutTasks { id: cutTasks; app: tw; edits: taskEdits; toast: toast; shared: main.clip }     // x p, the main window's cut (#4125)
    TaskTalk {
        id: talk
        app: tw; cli: cli; toast: toast
        onSent: { tw.readThread(); tw.load(); tw.pollRuns() }
        onAnswered: tw.pollRuns()
    }

    // The page's keys (TaskKeys' on a page), less those that move the main window. Answers whether e was one
    function press(e) {
        const k = e.key, t = e.text, task = openTask
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        // A held ⌘⌫ trashes once: its repeats (keyd's real key, or send_shortcut's lost release) would go on down the list (#4806)
        if (ctrl && (k === Qt.Key_Backspace || k === Qt.Key_Delete) && e.isAutoRepeat) return true
        if ((k === Qt.Key_Return || k === Qt.Key_Enter) && e.isAutoRepeat) return true     // a held ⏎ does one thing (TaskKeys, #4599)
        if (task && taskPage.isPaste(e)) { taskPage.pasteFiles(); return true }     // ⌘V: attached (#5570)
        if (ctrl || (k === Qt.Key_Insert && !shift)) {
            if (k === Qt.Key_C || k === Qt.Key_Insert) { if (!AppSelection.copy()) taskEdits.copyNumber(task) }
            else if (k === Qt.Key_Z) undoSteps.undo()
            else if (k === Qt.Key_R) load()
            else if (k === Qt.Key_Backspace || k === Qt.Key_Delete) taskEdits.trash(task)
            // Ctrl+D: as the Done button, which closes the window (#4097: ⌘D is the Drawer, x is to cut)
            else if (k === Qt.Key_D && shift && task) taskEdits.acknowledge(task)     // Seen (#4941), as the page's button
            else if (k === Qt.Key_D && task) taskEdits.finish(task, () => { if (!task.done) tw.visible = false })
            else return false
            return true
        }
        // Esc closes the window once no task before is left to go back to; ← ⌫ h only go back, never close it
        if (task && taskPage.innerKey(e)) {}               // ↓ ↑ j k among the tasks inside, ⏎ → l o open one (#4165)
        else if (k === Qt.Key_Escape || ((k === Qt.Key_Left || k === Qt.Key_Backspace || t === "h") && trail.length)) back()
        else if (!task) return false
        else if (taskPage.isSwapKey(e)) taskPage.swapPane()     // ⇧Tab: the note or Claude, the keys into it (#5159)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) taskRuns.enterKey()     // none while Claude asks (#4056)
        else if (t === "P") taskRuns.start("plan")         // ⇧P (#4097)
        else if (t === "x") cutTasks.cut(task)
        else if (t === "v" || t === "p") cutTasks.paste()  // the cut tasks inside this one (#4125); v as ⌘V (#4244)
        else if (t === "m" || t === "i") taskPage.focusMessage()
        else if (k === Qt.Key_Right || t === "l") taskPage.focusForward()
        else if (t === "t") taskRuns.tryIt()
        else if (t === "a") askMenu.open(taskPage.askItem, [task])
        else if (t === "N") taskEdits.add(task.id, "", "")
        else if (t === "c") taskEdits.copyNumber(task)
        else if (t === "C") taskEdits.copyNote(task)       // ⇧C (#4097)
        else if (t === "r" || k === Qt.Key_F2) taskEdits.rename(task)
        else if (t === "d" || k === Qt.Key_Delete) taskEdits.trash(task)
        else if (t === "T") taskRuns.terminal(task)
        else if (t === "e") taskPage.editNote()
        else if (k === Qt.Key_Space) taskPage.toggleNote()      // a long note whole, or folded again (#4086)
        else if (t === "w") dueMenu.open(taskPage.dueItem, task)
        else if (t === "W") duePanel.open(task)
        else if (t === "!") taskEdits.togglePriority(task)
        else if (t === "b") kindMenu.pick(taskPage.kindItem, [task])
        else if (t === "z") taskEdits.later(task)
        else return false
        return true
    }

    Item {
        id: keyRoot
        anchors.fill: parent
        focus: true
        Keys.onPressed: e => {
            if (ask.visible || doneAsk.visible || askNew.shown || duePanel.visible || duePopup.shown || dueMenu.shown || priorityMenu.shown
                || kindMenu.shown || taskPage.writing) return
            // A key a message field left unused stays there; Esc takes the keys back (ListKeys' fieldKey, #4045)
            // ⇧Tab in the message field: over to the note (#5159), before the field keeps the keys it left unused
            if (taskPage.messaging && taskPage.isSwapKey(e)) { taskPage.swapPane(); e.accepted = true; return }
            const f = keyRoot.Window.activeFocusItem
            if (f && f !== keyRoot && f.readOnly === false && typeof f.cursorPosition === "number") {
                if (e.key === Qt.Key_Escape) tw.keysBack()
                if (!(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) || e.key === Qt.Key_Escape) { e.accepted = true; return }
            }
            c.moved(e)
            sheet.pressed(e)
            if (e.accepted) return
            if (tw.press(e)) e.accepted = true
        }

        AppPointer { c: tw.look }
        // ⌘J: Note or Claude where they take turns, as the main window's page (TaskPage.turnClaude, #5591)
        Shortcut {
            sequences: ["Ctrl+J", "Meta+J"]
            enabled: !(ask.visible || doneAsk.visible || askNew.shown || duePanel.visible || duePopup.shown || sheet.shown)
            onActivated: if (taskPage.turnClaude()) tw.keysBack()
        }
        // A press outside the message field takes the keys from it (shell.qml's, #3947): passive, it only watches
        Item {
            anchors.fill: parent
            z: 100
            PointHandler {
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onActiveChanged: if (active) taskPage.letGo(point.scenePosition)
            }
        }

        TaskPage {
            id: taskPage
            anchors.fill: parent
            visible: tw.openTask !== null
            c: tw.look
            task: tw.openTask || ({})
            st: tw.openTask ? tw.states[tw.openTask.id] || ({}) : ({ kind: "", last: "", address: "" })
            inner: tw.openTask ? Status.children(tw.openTask, tw.tasks).tasks : []
            states: tw.states
            tasks: tw.tasks
            lines: talk.outbox.merged(tw.openId, tw.lines)
            loading: tw.readingId !== "" && tw.readingId === tw.openId
            outbox: talk.outbox
            backShown: tw.trail.length > 0
            backTo: { const p = tw.tasks.find(t => t.id === tw.trail[tw.trail.length - 1]); return p ? "#" + p.number : "" }
            look: tw.openTask ? tw.looks[tw.openTask.list_id] || ({}) : ({})
            toast: toast
            startKind: taskRuns.starting && taskRuns.startId === tw.openId ? taskRuns.startKind : ""
            onBack: tw.back()
            onCopyNumber: taskEdits.copyNumber(tw.openTask)
            onWork: taskRuns.start("do")
            onTerminal: taskRuns.terminal(tw.openTask)
            outside: tw.openTask ? Status.outside(tw.openTask, tw.sessions) : null
            onShowOutside: taskRuns.showOutside(tw.openTask)
            trial: taskRuns.trial
            onTryIt: taskRuns.tryIt()
            onLand: repo => taskRuns.land(tw.openTask, repo)
            landing: taskRuns.landingId === tw.openId && tw.openId !== ""
            picksAccount: taskRuns.picksAccount
            account: taskRuns.account
            onPickAccount: taskRuns.pickAccount()
            onAsk: askMenu.open(taskPage.askItem, tw.openTask ? [tw.openTask] : [])
            onPermit: (allow, chosen, request) => talk.permit(allow, chosen, "", request)
            // Done closes the window, the task finished with (as the main window's page goes back to its list)
            onSeen: taskEdits.acknowledge(tw.openTask)
            now: tw.now
            onToggleDone: { const t = tw.openTask; taskEdits.finish(t, () => { if (t && !t.done) tw.visible = false }) }
            onTickStep: (k, on) => taskEdits.tickStep(tw.openTask, k, on)
            onOpenNumber: n => tw.openNumber(n)
            onStopWaiting: taskEdits.stopWaiting(tw.openTask)
            onOpenTask: t => tw.open(t)
            onCopyInner: t => taskEdits.copyNumber(t)
            onDoInner: t => taskRuns.start("do", t)
            onUndoAdded: sids => undoSteps.undo({ sid: sids[0], sids: sids })
            onAddInside: taskEdits.add(tw.openTask.id, "", "")
            onMoveInside: (t, where, failed) => taskEdits.moveInside(t, where, failed)
            onSend: text => talk.send(text)
            onEdit: (old, text) => talk.edit(old, text)     // a queued message changed (↑, #4052), as the main window's
            onRetry: line => talk.retry(line)
            onDiscard: line => talk.outbox.discard(tw.openId, line)
            onLeaveField: tw.keysBack()
            onPickDue: anchor => dueMenu.open(anchor, tw.openTask)
            onPickPriority: anchor => {
                const p = tw.openTask ? tw.openTask.priority || "normal" : "normal"
                priorityMenu.open(anchor, [{ text: "High", id: "high", glyph: "flag", detail: p === "high" ? "now" : "" },
                                           { text: "Normal", id: "normal", glyph: "minus", detail: p === "normal" ? "now" : "" },
                                           { text: "Low", id: "low", glyph: "arrow-down", detail: p === "low" ? "now" : "" }])
            }
            onPickKind: anchor => kindMenu.pick(anchor, tw.openTask ? [tw.openTask] : [])
            onLater: taskEdits.later(tw.openTask)
            onNoteWritten: (id, text) => taskEdits.noteWritten(id, text)
            onNoteLeft: (id, before, text) => taskEdits.noteGiven(id, before, text)
        }
        TaskRuns { id: taskRuns; c: tw.look; app: tw; cli: cli; toast: toast; page: taskPage }
        DuePanel { id: duePanel; c: tw.look; app: tw; edits: taskEdits; onVisibleChanged: if (!visible) tw.keysBack() }
        DuePopup { id: duePopup; c: tw.look; edits: taskEdits; onClosed: tw.keysBack() }
        DueMenu { id: dueMenu; c: tw.look; edits: taskEdits; popup: duePopup; today: tw.today; onClosed: tw.keysBack() }
        AskMenu { id: askMenu; c: tw.look; app: tw; cli: cli; toast: toast; onClosed: tw.keysBack() }
        KindMenu { id: kindMenu; c: tw.look; app: tw; edits: taskEdits; onClosed: tw.keysBack() }
        DoneAsk { id: doneAsk; c: tw.look; onVisibleChanged: if (!visible) tw.keysBack() }
        AppMenu {
            id: priorityMenu
            c: tw.look
            title: "Priority"
            menuWidth: 220
            onPicked: item => { if (tw.openTask && item.id !== (tw.openTask.priority || "normal")) taskEdits.save(tw.openTask, { priority: item.id }) }
            onClosed: tw.keysBack()
        }
        KeySheet {
            id: sheet
            c: tw.look
            groups: [
                { title: "This window", keys: [Shared.line("close", "Close it (or back to the task before)"), ["⌘W", "Close it"], Shared.line("reload", "Read the tasks again")] },
                { title: "Claude", keys: [["⏎", "Do task, Continue, or Stop while it works (not while Claude asks)"], ["⇧⏎", "Do task of the task inside picked (j k)"], ["⇧P", "Create plan"], ["a", "Ask"],
                                          ["m  i", "Write to the session (Esc: back to the keys)"],
                                          ["⇧Tab", "Note or Claude, the keys into it: from the page, the note or the field"], Shared.like("claude", "⌘J", "Claude in a narrow window, the keys in its field; again, the note"), Shared.like("open", "→  l", "To Claude's question, else the field"),
                                          ["t", "Try its change"], ["⇧T", "The session in a terminal of its own"]] },
                { title: "Changing", keys: [["Ctrl D", "Done (closes the window), or open again"], ["⇧N", "A task inside it"],
                                            Shared.line("copy", "Copy the number"), ["⇧C", "Copy the note"], Shared.line("rename"), Shared.like("delete", "d  ⌘⌫", "To the trash"),
                                            ["e", "Into the note, to write (it saves by itself)"], ["Space", "A long note whole, or folded"], ["w  ⇧W", "Due"], ["!", "High priority"], ["b", "Type"], ["z", "Later"],
                                            Shared.line("undo", "Undo the last change made here")] },
                NoteKeys.group
            ]
        }
        AppPrompt {
            id: ask
            c: tw.look
            buttons: true
            onClosed: tw.keysBack()
            function open(title, hint, initial, then, ok) {
                ask.okLabel = ok || "Add"
                ask.ask(title, initial, text => { if (text) then(text) }, -1, hint)
            }
        }
        NewTaskPrompt { id: askNew; c: tw.look; edits: taskEdits; today: tw.today; toast: toast; onClosed: tw.keysBack() }
        AppToast { id: toast; c: tw.look }
    }
}
