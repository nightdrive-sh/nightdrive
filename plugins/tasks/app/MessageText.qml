import QtQuick
import qs
import qs.kit

// Claude's reply in a task's or the PM's conversation (the kit's ClaudeThread, given as its reply by Thread.qml): the
// kit's ClaudeReply (Markdown, code blocks with a copy button), and "✅ Valmis: #N" as its very last line a card under
// the rest (DoneCard, #4091); the same words anywhere else stay words.
Column {
    id: root
    required property var c
    property string text: ""
    property var linkMenu: null        // the thread's AppLinkMenu: a right click on a link opens it (#4085)
    property var refs: null            // the thread's #N pattern (Thread.refs, #4148): a click opens the task
    property var refDone: null         // id => whether that task is done, marked so (Thread.refDone, #6369)
    property bool refPills: false      // each #N on a pill
    property var tasks: []             // the window's tasks: the done card's title
    property int own: 0                // the thread's own task: its done card is only Done · #N
    signal openNumber(int n)           // the done card or a #N clicked
    spacing: 12

    // The finished turn's line (the user's CLAUDE.md: exactly "✅ Valmis: #N", last), trailing blank lines aside. The
    // emoji may come with its variation selector. Only the last line: quoted or mentioned mid-reply, it stays text.
    readonly property var done: /(^|\n)✅️? Valmis: #(\d+)\s*$/.exec(text)
    readonly property int doneNumber: done ? +done[2] : 0
    readonly property string body: done ? text.slice(0, done.index) : text

    ClaudeReply {
        width: root.width
        visible: root.body.trim() !== ""
        c: root.c
        text: root.body
        linkMenu: root.linkMenu
        refs: root.refs
        // A #N's title under it when the pointer rests on it: a number alone told nothing (#4170)
        refTip: id => (root.tasks.find(t => t.number === +id.slice(1)) || {}).title || ""
        refDone: root.refDone
        refPills: root.refPills
        onOpenRef: id => root.openNumber(parseInt(id.slice(1)))
    }
    DoneCard {
        visible: root.doneNumber > 0
        width: root.width
        c: root.c
        number: root.doneNumber
        tasks: root.tasks
        own: root.own
        onOpen: n => root.openNumber(n)
    }
}
