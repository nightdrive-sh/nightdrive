import QtQuick
import qs
import qs.kit
import "kit/TaskNumber.js" as TaskNumber

// A task's or the project manager's conversation: the kit's ClaudeThread (#4117, shared with Story) with what is
// Tasks' own. Claude's replies end in a done card (MessageText, #4091), another session's message has its heading
// (SessionMessage, #3938), the tasks the session added are a card (AddedCard, #4481), a task's #N is a link to it (refs, #4148), a picture pasted is kept with the task or the project (lib/paste.py through Cli), and the
// empty pane says what a task's state means: no session yet, one that asks in another task (#3904), or a terminal's
// session at work on it (#3994) with Show terminal.
ClaudeThread {
    id: thread
    property var tasks: []            // the window's tasks: a done card's title (DoneCard, #4091)
    property double tasksAt: 0        // when their read began, ms: a task added since isn't in them yet (AddedCard, #5913)
    property int own: 0               // a task's page: its number, whose done card opens nothing (the PM's: 0)
    signal openNumber(int n)          // a #N chip in another session's message, a reply's done card
    property int askedIn: 0           // another task whose session did this one's work and asks there (#3904)
    // A session outside Tasks that works on it (Status.outside, #3994: a terminal's), shown in place of "No session
    // yet" with its state and a button to its terminal: {name, kind, label, address}, null for none
    property var outside: null
    signal showOutside()
    readonly property bool inTerminal: !hasSession && !askedIn && !!outside
    property bool reopens: false       // a done task's: a message opens it again and is its session's turn (#4015)
    // A task's #N in the conversation, Claude's or yours, is a link (ClaudeReply.refs, #4148): a click opens the task,
    // a right click copies #N. What is one: TaskNumber.js
    refs: TaskNumber.PATTERN
    // and the pointer resting on one shows the task's title (#4170), in your lines; the replies' MessageText its own
    refTip: id => (thread.tasks.find(t => t.number === +id.slice(1)) || {}).title || ""
    // One marked done by the user is dimmer, a check in place of its # (AppText.refDone, #6369), so nobody opens it to see whether it
    // is; Ready, which waits for the user's look, isn't done. The window's tasks have every done one, however old; one
    // not among them (deleted, or not read yet) has no mark
    property var refDone: id => false
    property bool refPills: true
    // A new function only when a task was done or opened again: the rows look at their numbers again then (ClaudeSaid),
    // not at each read of the tasks
    property string doneNumbers: ""
    function readDone() {
        const now = tasks.filter(t => t.done && t.number).map(t => "#" + t.number)
        const key = now.slice().sort().join(" ")
        if (key === doneNumbers) return
        doneNumbers = key
        const set = {}
        for (const id of now) set[id] = true
        refDone = id => set[id] === true
    }
    onTasksChanged: readDone()
    Component.onCompleted: readDone()
    onOpenRef: id => openNumber(parseInt(id.slice(1)))
    // Another session's messages opened whole (SessionMessage.key, #4415): kept here, as the view makes a row again
    // once it scrolls back into sight
    property var fromOpen: ({})
    function toggleFrom(key) { const o = Object.assign({}, fromOpen); o[key] = !o[key]; fromOpen = o }

    emptyTitle: hasSession ? "The session has said nothing yet."
              : askedIn ? "No session of its own: #" + askedIn + "'s session did its work and asks there."
              : outside ? "Worked on in a terminal: " + (outside.name || "a Claude session")
                        : "No session yet."
    emptyText: hasSession ? ""
             : askedIn ? "Asks in #" + askedIn + " → above takes you to it."
             : outside ? (outside.kind === "ended" ? outside.label + ": its terminal has closed. Do task starts a session here."
                          : outside.kind === "working" ? "Do task would start a second session beside it."
                                                       : outside.label + ". Do task would start a second session beside it.")
                       : "Do task starts the work; Ask (a) has Create plan, which talks it through with you first, and questions to Claude about it."
    hint: reopens ? "Message Claude: opens the task again…"
        : hasSession ? "Message Claude…"
        : inTerminal && outside.kind !== "ended" ? "Message Claude: starts a session here, beside the terminal's…"
                                                 : "Message Claude: starts the session…"
    emptyWorking: working || inTerminal && outside.kind === "working"
    pasteCli: pasteRunner
    Cli { id: pasteRunner }

    emptyExtra: AppButton {
        visible: thread.inTerminal && thread.outside.address !== ""
        c: thread.c
        strong: true
        glyph: "square-terminal"
        label: "Show terminal"
        onClicked: thread.showOutside()
    }
    reply: Component {
        MessageText {
            c: thread.c
            refs: thread.refs
            refDone: thread.refDone
            refPills: thread.refPills
            tasks: thread.tasks
            own: thread.own
            onOpenNumber: n => thread.openNumber(n)
        }
    }
    // Another session's message, or the tasks this session added (AddedCard, #4481: from.kind "added"), whose Do task
    // and Undo the page or the PM pane carry out
    signal doNumber(int n)
    signal undoAdded(var sids)
    taskCards: false      // its own AddedCard, with Do task and Undo (fromReply below)
    fromReply: Component {
        Item {
            id: fromItem
            property var from: ({})
            property string text: ""
            property var linkMenu: null
            implicitHeight: one.item ? one.item.implicitHeight : 0
            Loader {
                id: one
                width: parent.width
                sourceComponent: fromItem.from.kind === "added" ? addedCard : sessionMessage
                Binding { target: one.item; property: "from"; value: fromItem.from; when: !!one.item }
                Binding { target: one.item; property: "text"; value: fromItem.text; when: !!one.item }
                Binding { target: one.item; property: "linkMenu"; value: fromItem.linkMenu; when: !!one.item }
            }
        }
    }
    Component {
        id: sessionMessage
        SessionMessage {
            c: thread.c
            keep: thread
            refs: thread.refs
            refDone: thread.refDone
            refPills: thread.refPills
            tasks: thread.tasks
            own: thread.own
            onOpenNumber: n => thread.openNumber(n)
        }
    }
    Component {
        id: addedCard
        AddedCard {
            c: thread.c
            keep: thread
            tasks: thread.tasks
            tasksAt: thread.tasksAt
            onOpenNumber: n => thread.openNumber(n)
            onDoNumber: n => thread.doNumber(n)
            onUndo: sids => thread.undoAdded(sids)
        }
    }
}
