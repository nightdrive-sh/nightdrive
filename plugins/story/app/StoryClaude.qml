import QtQuick
import qs
import qs.kit

// The story's own Claude on the right of the window (#4117): the kit's ClaudeThread, as Tasks' project manager pane is,
// over `story chat` (lib/chat.py: Tasks' `tasks chat`). One conversation per story, kept across closing and opening
// the window; it works in the story's folder and knows its overview and characters from the story's .claude/CLAUDE.md.
// What is written goes to it at once, faint until it has it, Queued while a turn runs (the kit's ClaudeOutbox); Stop
// while it works, ⋯ New conversation, ✕ hides the pane (⌘J brings it back). A FocusScope, so the window can tell
// when the keys are in it (activeFocus).
FocusScope {
    id: pane
    required property var c
    required property var store
    property var toast: null
    signal hide()
    signal leave()                        // Esc in the field: the keys back to the window

    readonly property string project: store.project
    readonly property string where: store.path      // the outbox's key: the story's folder
    property var info: ({})               // story chat show --json: session, running, ask, thread…
    readonly property var ask: info.running ? info.ask || null : null
    readonly property bool working: !!info.running && !ask
    property bool busy: false

    function focusField() { thread.focusField() }
    // The keys to the question card when one waits, else the field
    function focusForward() { thread.focusForward() }
    // The drafts' ids in Claude's replies as links (#4118): refs a RegExp of them (ClaudeReply.refs), a click openRef
    property var refs: null
    signal openRef(string id)

    AppCli { id: cli; command: pane.store.command; failure: "That didn't work: story log says why." }
    ClaudeOutbox { id: outbox }

    function read() {
        const p = project, key = where
        if (!p) { info = {}; return }
        cli.run(["-p", p, "chat", "show", "--json"], d => {
            if (d) outbox.seen(key, d.thread || [])
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            if (d && project === p && JSON.stringify(d) !== JSON.stringify(info)) info = d
        })
    }
    onProjectChanged: { info = {}; read() }
    // While it shows and has a session: its turns come in as they are written
    Timer { interval: 2500; repeat: true; running: pane.visible && !!pane.info.session; onTriggered: pane.read() }
    onVisibleChanged: if (visible) read()

    function send(text) {
        const p = project, key = where
        if (!p) return
        // While its question waits, what is written answers it, as in Tasks
        if (ask && ask.tool === "AskUserQuestion") {
            const asked = (ask.input || {}).questions || []
            if (asked.length === 1) permit(true, [text])
            else permit(false, [], text)
            return
        }
        busy = true
        const sent = outbox.add(key, text, info.thread || [])
        cli.run(["-p", p, "chat", "say", "--json", "--", text], (d, err) => {
            busy = false
            outbox.set(key, sent, d ? (d.queued ? "queued" : "sent") : "failed", err)
            read()
        })
    }
    // A queued message changed in its place (↑ in the field, #4052)
    function edit(old, text) {
        const p = project, key = where
        outbox.edit(key, old, text, info.thread || [])
        cli.run(["-p", p, "chat", "say", "--json", "--replace=" + old, "--", text], (d, err) => {
            if (!d || !d.replaced) outbox.unedit(key, old, text)
            if (!d) { if (toast) toast.show(err, { danger: true }); return }
            if (!d.replaced) {
                outbox.set(key, outbox.add(key, text, info.thread || []), d.queued ? "queued" : "sent")
                if (toast) toast.show("Claude had it already: sent as a new message")
            }
            read()
        })
    }
    function permit(allow, chosen, said) {
        const p = project, key = where
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer=" + a)    // = : an answer may begin with -
        if (said) answers.push("--say=" + said)
        const sent = said ? outbox.add(key, said, info.thread || [])
                   : answers.length ? outbox.answer(key, info.thread || [], ask, chosen) : 0
        cli.run(["-p", p, "chat", "permit", "--json"].concat(answers, ["--", allow ? "allow" : "deny"]), (d, err) => {
            if (sent) outbox.set(key, sent, d ? "sent" : "failed", err)
            else if (!d && toast) toast.show(err, { danger: true })
            read()
        })
    }
    function retry(line) {
        const again = outbox.again(where, line)
        if (again.chosen) permit(true, again.chosen)
        else send(again.text)
    }
    function stop() {
        cli.run(["-p", project, "chat", "stop", "--json"], (d, err) => {
            if (!d && toast) toast.show(err, { danger: true })
            read()
        })
    }
    function newConversation() {
        cli.run(["-p", project, "chat", "new", "--json"], (d, err) => {
            if (!d) { if (toast) toast.show(err, { danger: true }); return }
            info = {}
            read()
            focusField()
            if (toast) toast.show("A new conversation: what you write starts it")
        })
    }

    ClaudeThread {
        id: thread
        anchors.fill: parent
        c: pane.c
        title: "Claude"
        lines: outbox.merged(pane.where, pane.info.thread || [])
        working: pane.working
        hasSession: !!pane.info.session
        emptyTitle: pane.project ? "Ask Claude about " + pane.project : "No story open"
        emptyText: pane.project ? "It reads the overview and the characters before it answers: who someone is, "
                                  + "what fits the story. It writes only when you ask." : ""
        hint: pane.info.session ? "Message Claude…" : "Ask about the story…"
        toast: pane.toast
        ask: pane.ask
        where: pane.where
        onSend: text => pane.send(text)
        onEdit: (old, text) => pane.edit(old, text)
        onAnswered: (allow, chosen) => pane.permit(allow, chosen)
        onRetry: line => pane.retry(line)
        onDiscard: line => outbox.discard(pane.where, line)
        onLeave: pane.leave()
        refs: pane.refs
        onOpenRef: id => pane.openRef(id)
    }

    // Stop while a turn runs, ⋯ and ✕ on the heading's line, as the PM pane's
    Row {
        anchors.right: parent.right; anchors.rightMargin: 10
        y: 9
        spacing: 4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            rightPadding: 6
            text: pane.busy && !pane.info.session ? "Starting…"
                : pane.ask ? (pane.ask.tool === "AskUserQuestion" ? "Asks you" : "Waits for your OK") : ""
            font.family: pane.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: pane.ask && pane.ask.tool === "AskUserQuestion" ? pane.c.danger : pane.ask ? pane.c.warning : pane.c.dim
        }
        AppIconButton {
            c: pane.c
            visible: !!pane.info.running || (pane.info.background || []).length > 0
            glyph: "square-stop"; glyphSize: 14
            tip: pane.info.running ? "Stop" : "Stop what runs in the background"
            tipAlign: "right"
            onClicked: pane.stop()
        }
        AppIconButton {
            id: more
            c: pane.c
            visible: !!pane.info.session
            glyph: "ellipsis"; glyphSize: 16
            onClicked: moreMenu.open(more, [{ text: "New conversation", act: "new", glyph: "plus",
                detail: "This one ends; what you write starts another" }])
        }
        AppIconButton {
            c: pane.c
            glyph: "x"; glyphSize: 15
            tip: "Hide"
            keys: "⌘J"
            tipAlign: "right"
            onClicked: pane.hide()
        }
    }
    AppMenu {
        id: moreMenu
        c: pane.c
        title: "Claude"
        search: false
        menuWidth: 340
        onPicked: item => { if (item.act === "new") pane.newConversation() }
    }
}
