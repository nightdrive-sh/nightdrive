import QtQuick
import Quickshell
import qs
import qs.kit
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
    readonly property double tasksAt: main.tasksAt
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
    readonly property var quick: main.quick             // a step's Run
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
    property string readingId: ""       // its thread's first read not come yet: a turning mark (PageReads)
    onOpenIdChanged: pageReads.opened()

    Cli { id: cli }
    PageReads {
        id: pageReads
        app: tw; cli: cli; threads: tw.main.threadCache; talk: talk; runs: taskRuns
        front: tw.inFront; ended: tw.ended
    }
    function readThread() { pageReads.readThread() }
    // A turn's end, read by the main window: the conversation and what there is to try, read here too
    Connections { target: tw.main; enabled: !tw.ended; function onRunsChanged() { tw.readThread(); taskRuns.readTrial() } }

    UndoSteps { id: undoSteps; app: tw; cli: cli; toast: toast }
    TaskEdits { id: taskEdits; app: tw; cli: cli; toast: toast; undos: undoSteps; ask: ask; askNew: askNew; confirm: doneAsk }
    CutTasks { id: cutTasks; app: tw; edits: taskEdits; toast: toast; shared: main.clip }     // x p, the main window's cut (#4125)
    TaskTalk {
        id: talk
        app: tw; cli: cli; toast: toast
        onSent: { tw.readThread(); tw.load(); tw.pollRuns() }
        onAnswered: tw.pollRuns()
    }

    // What a page's keys open (PageKeys), as the main window's functions of the same names
    function editNote() { taskPage.editNote() }
    function editDue(t) { dueMenu.open(taskPage.dueItem, t) }
    function editDueAll(t) { duePanel.open(t) }
    function pickKind(t) { kindMenu.pick(taskPage.kindItem, [t]) }
    function askAbout(t) { askMenu.open(taskPage.askItem, [t]) }
    readonly property alias pressing: keys          // its AppKeys, for a test's keys
    // A panel over the page: its keys are its own
    readonly property bool panelled: ask.visible || doneAsk.visible || askNew.shown || duePanel.visible || duePopup.shown || dueMenu.shown
        || priorityMenu.shown || kindMenu.shown || askMenu.shown

    Item {
        id: keyRoot
        anchors.fill: parent
        focus: true
        // The page's keys, less those that move the main window. Esc closes the window once no task before is left to
        // go back to; ← ⌫ h only go back, never close it
        PageKeys {
            id: pageKeys
            app: tw; page: taskPage; edits: taskEdits; runs: taskRuns; clip: cutTasks
            leave: esc => { if (esc || tw.trail.length) tw.back() }
            finished: () => { tw.visible = false }
        }
        AppKeys {
            id: keys
            app: "tasks"; c: tw.look; list: keyRoot; sheet: sheet
            marks: false
            sheetTakes: false
            enabled: !tw.panelled && !taskPage.writing && pageKeys.within(keyRoot)
            Keys.enabled: enabled
            overPanel: ["claude"]                       // from the note too
            inFields: ["Ctrl D", "Ctrl ⇧D"]
            ownRepeats: ["undo"]
            does: pageKeys.guarded(Object.assign({
                undo: () => undoSteps.undo(),
                reload: () => tw.load(),
                // ⌘J: Note or Claude where they take turns, as the main window's page (TaskPage.turnClaude, #5591)
                claude: () => { if (!tw.panelled && pageKeys.within(keyRoot) && taskPage.turnClaude()) tw.keysBack() },
                quit: () => {}                          // Tasks itself goes on; ⌘W and Esc close this window
            }, tw.openTask ? pageKeys.does : { close: () => tw.back(), panes: () => pass }), sheet)
            own: tw.openTask ? pageKeys.own : ({})
        }

        AppPointer { c: tw.look }
        // A press outside the message field takes the keys from it (shell.qml's, #3947): passive, it only watches
        Item {
            anchors.fill: parent
            z: 100
            PointHandler {
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onActiveChanged: if (active) taskPage.letGo(point.scenePosition)
            }
            AppMouseNav { enabled: !tw.panelled; canBack: tw.trail.length > 0 && !taskPage.writing; onBack: if (canBack) tw.back() }
        }

        OpenPage {
            id: taskPage
            anchors.fill: parent
            visible: tw.openTask !== null
            c: tw.look; app: tw; toast: toast; edits: taskEdits; runs: taskRuns; talk: talk; undos: undoSteps
            dueMenu: dueMenu; kindMenu: kindMenu; priorityMenu: priorityMenu
            backShown: tw.trail.length > 0
            backTo: { const p = tw.tasks.find(t => t.id === tw.trail[tw.trail.length - 1]); return p ? "#" + p.number : "" }
            onBack: tw.back()
            // Done closes the window, the task finished with (as the main window's page goes back to its list)
            finished: () => { tw.visible = false }
        }
        TaskRuns { id: taskRuns; c: tw.look; app: tw; cli: cli; toast: toast; page: taskPage }
        DuePanel { id: duePanel; c: tw.look; app: tw; edits: taskEdits; onVisibleChanged: if (!visible) tw.keysBack() }
        DuePopup { id: duePopup; c: tw.look; edits: taskEdits; onClosed: tw.keysBack() }
        DueMenu { id: dueMenu; c: tw.look; edits: taskEdits; popup: duePopup; today: tw.today; onClosed: tw.keysBack() }
        AskMenu { id: askMenu; c: tw.look; app: tw; cli: cli; toast: toast; onClosed: tw.keysBack() }
        KindMenu { id: kindMenu; c: tw.look; app: tw; edits: taskEdits; onClosed: tw.keysBack() }
        DoneAsk { id: doneAsk; c: tw.look; onVisibleChanged: if (!visible) tw.keysBack() }
        PriorityMenu { id: priorityMenu; c: tw.look; app: tw; edits: taskEdits }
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
        AskText { id: ask; c: tw.look; onClosed: tw.keysBack() }
        NewTaskPrompt { id: askNew; c: tw.look; edits: taskEdits; today: tw.today; toast: toast; onClosed: tw.keysBack() }
        AppToast { id: toast; c: tw.look }
    }
}
