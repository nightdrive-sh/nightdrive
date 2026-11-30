import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A project's own project manager beside its tasks (#3886, lib/pm.py): its Claude session's conversation (Thread),
// what it is doing, Stop while it works, and ✕ to put it away (⇧M brings it back). What is written goes to it as on
// a task's page: the first line starts it, with the PM's prompt before it, in the project's folder (none asks for
// one, as Do task does). Its data is its own (`tasks pm show`), read here, so shell.qml only places it.
Item {
    id: pane
    required property var c
    required property var app             // shell.qml's window: sessions, runs, askFolder, keysBack
    required property var cli
    required property var toast
    property var view: ({})               // the project on show (Status.sources' row)
    readonly property string listId: view.kind === "list" ? view.id || "" : ""
    property var info: ({})               // pm show --json: session, name, last, thread
    readonly property var st: Status.state({ session: info.session || "", last: info.last || "" }, app.sessions, app.runs)
    property bool busy: false
    signal hide()
    signal changed()                      // a turn started or stopped: the window reads its runs again

    function focusField() { thread.focusField() }
    function read() {
        const id = listId
        if (!id) { info = {}; return }
        cli.run(["pm", "--json", "show", "--", id], d => {
            if (d) outbox.seen(id, d.thread || [])
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            if (d && listId === id && JSON.stringify(d) !== JSON.stringify(info)) info = d
        })
    }
    onListIdChanged: { info = {}; read() }
    // While it has a session and shows: its turns come in as they are written
    Timer { interval: 3000; repeat: true; running: pane.visible && !!pane.info.session; onTriggered: pane.read() }
    // A turn's end changes its last line and state: read then too
    Connections {
        target: pane.app
        function onRunsChanged() { if (pane.info.session && pane.st.kind !== "working") pane.read() }
        // A change from elsewhere (`tasks pm` in a terminal, a task's report) comes as a read of the tasks
        function onTasksChanged() { if (pane.visible) pane.read() }
    }

    function send(text) {
        const id = listId, name = view.name || ""
        // While its question waits, what is written answers it, as on a task's page (shell.qml send)
        const ask = st.ask
        if (ask && ask.tool === "AskUserQuestion") {
            const asked = (ask.input || {}).questions || []
            if (asked.length === 1) permit(true, [text])
            else permit(false, [], text)
            return
        }
        busy = true
        // In the thread at once, faint until it has it, Queued while a turn runs, red if it didn't go (#3926)
        const sent = outbox.add(id, text, info.thread || [])
        cli.run(["pm", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", "say", id, text]),
                (d, err) => {
                    busy = false
                    if (d) {
                        outbox.set(id, sent, d.queued ? "queued" : "sent")
                        read(); changed()
                        return
                    }
                    if (/no folder/.test(err)) { outbox.drop(id, sent); app.askFolder(id, name, () => send(text)) }
                    else outbox.set(id, sent, "failed", err)
                })
    }
    function permit(allow, chosen, said) {
        const id = listId
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer=" + a)    // = : an answer may begin with -
        if (said) answers.push("--say=" + said)
        const sent = said ? outbox.add(id, said, info.thread || [])
                   : answers.length ? outbox.answer(id, info.thread || [], st.ask, chosen) : 0
        cli.run(["pm", "--json"].concat(answers, ["--", "permit", id, allow ? "allow" : "deny"]), (d, err) => {
            if (sent) outbox.set(id, sent, d ? "sent" : "failed", err)
            else if (!d) toast.show(err, { danger: true })
            changed()
        })
    }
    function retry(line) {
        const again = outbox.again(listId, line)
        if (again.chosen) permit(true, again.chosen)
        else send(again.text)
    }
    Outbox { id: outbox }
    function stop() {
        cli.run(["pm", "--json", "--", "stop", listId], (d, err) => {
            if (!d) toast.show(err, { danger: true })
            changed()
        })
    }

    Thread {
        id: thread
        anchors.fill: parent
        c: pane.c
        title: "Project manager"
        lines: outbox.merged(pane.listId, pane.info.thread || [])
        kind: pane.st.kind
        hasSession: !!pane.info.session
        emptyTitle: hasSession ? "It has said nothing yet." : "No project manager yet."
        emptyText: hasSession ? ""
            : "Write what you want done in " + (pane.view.name || "this project")
              + ": it plans it with you, one question at a time, then starts the tasks' sessions and follows them."
        hint: hasSession ? "Message the project manager…" : "Message it: starts the project manager…"
        ask: pane.st.ask || null
        onSend: text => pane.send(text)
        onRetry: line => pane.retry(line)
        onDiscard: line => outbox.discard(pane.listId, line)
        onLeave: pane.app.keysBack()
        onAnswered: (allow, chosen) => pane.permit(allow, chosen)
    }
    // Its state, Stop while a turn runs here, and ✕, on the heading's line
    Row {
        anchors.right: parent.right; anchors.rightMargin: 10
        y: 9
        spacing: 4
        // The list's mark and colours (#3935), so Working turns in violet here as on its rows and the task's page
        StatusMark {
            anchors.verticalCenter: parent.verticalCenter
            visible: !pane.busy && stateLabel.text !== ""
            c: pane.c
            kind: pane.st.kind
        }
        Text {
            id: stateLabel
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            leftPadding: 2; rightPadding: 6
            text: pane.busy ? "Starting…" : Status.label(pane.st.kind === "closed" ? "" : pane.st.kind)
            font.family: pane.c.font; font.pixelSize: 13; font.weight: Font.Medium
            color: pane.busy ? pane.c.dim : pane.st.kind === "asking" ? pane.c.danger
                 : pane.st.kind === "permission" ? pane.c.warning : pane.c.primary
        }
        AppIconButton {
            c: pane.c
            visible: pane.st.running
            glyph: "square-stop"; glyphSize: 14
            tip: "Stop"
            tipAlign: "right"
            onClicked: pane.stop()
        }
        AppIconButton {
            c: pane.c
            glyph: "x"; glyphSize: 15
            tip: "Hide"
            keys: "⇧M"
            tipAlign: "right"
            onClicked: pane.hide()
        }
    }
}
