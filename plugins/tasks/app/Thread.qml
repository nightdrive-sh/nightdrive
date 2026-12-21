import QtQuick
import qs
import qs.kit

// A task's or the project manager's conversation: the kit's ClaudeThread (#4117, shared with Story) with what is
// Tasks' own. Claude's replies end in a done card (MessageText, #4091), another session's message has its heading
// (SessionMessage, #3938), the tasks the session added are a card (AddedCard, #4481), a task's #N is a link to it (refs, #4148), a picture pasted is kept with the task or the project (lib/paste.py through Cli), and the
// empty pane says what a task's state means: no session yet, one that asks in another task (#3904), or a terminal's
// session at work on it (#3994) with Show terminal.
ClaudeThread {
    id: thread
    property var tasks: []            // the window's tasks: a done card's title (DoneCard, #4091)
    property int own: 0               // a task's page: its number, whose done card opens nothing (the PM's: 0)
    signal openNumber(int n)          // a #N chip in another session's message, a reply's done card
    property int askedIn: 0           // another task whose session did this one's work and asks there (#3904)
    // A session outside Tasks that works on it (Status.outside, #3994: a terminal's), shown in place of "No session
    // yet" with its state and a button to its terminal: {name, kind, label, address}, null for none
    property var outside: null
    signal showOutside()
    readonly property bool inTerminal: !hasSession && !askedIn && !!outside
    // ⌘K in the field opens the window's jumper (JumpMenu, #5648) rather than Qt's delete to the line's end, as it
    // does outside it (TaskKeys); ⌘ comes as Ctrl or Meta. None (a task's own window): the field's own key
    property var jumper: null
    appKey: e => {
        if (!jumper || e.key !== Qt.Key_K || !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))
            || (e.modifiers & (Qt.ShiftModifier | Qt.AltModifier))) return false
        jumper.jump()
        return true
    }
    property bool reopens: false       // a done task's: a message opens it again and is its session's turn (#4015)
    // A task's #N in the conversation, Claude's or yours, is a link (ClaudeReply.refs, #4148): a click opens the task,
    // a right click copies #N. Not inside a word (a page's #12), nor past six digits (a colour's #123456)
    refs: /\B(#\d{1,6})\b/g
    // and the pointer resting on one shows the task's title (#4170), in your lines; the replies' MessageText its own
    refTip: id => (thread.tasks.find(t => t.number === +id.slice(1)) || {}).title || ""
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
            onOpenNumber: n => thread.openNumber(n)
            onDoNumber: n => thread.doNumber(n)
            onUndo: sids => thread.undoAdded(sids)
        }
    }
}
