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
            permit(true, ((ask.input || {}).questions || []).map(() => text))
            return
        }
        busy = true
        cli.run(["pm", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", "say", id, text]),
                (d, err) => {
                    busy = false
                    if (d) {
                        if (d.queued) toast.show("The project manager gets it once this turn ends")
                        read(); changed()
                        return
                    }
                    if (/no folder/.test(err)) app.askFolder(id, name, () => send(text))
                    else toast.show(err, { danger: true })
                })
    }
    function permit(allow, chosen) {
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer", a)
        cli.run(["pm", "--json"].concat(answers, ["--", "permit", listId, allow ? "allow" : "deny"]), (d, err) => {
            if (!d) toast.show(err, { danger: true })
            changed()
        })
    }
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
        lines: pane.info.thread || []
        kind: pane.st.kind
        hasSession: !!pane.info.session
        emptyTitle: hasSession ? "It has said nothing yet." : "No project manager yet."
        emptyText: hasSession ? ""
            : "Write what you want done in " + (pane.view.name || "this project")
              + ": it plans it with you, one question at a time, then starts the tasks' sessions and follows them."
        hint: hasSession ? "Message the project manager…" : "Message it: starts the project manager…"
        ask: pane.st.ask || null
        onSend: text => pane.send(text)
        onLeave: pane.app.keysBack()
        onAnswered: (allow, chosen) => pane.permit(allow, chosen)
    }
    // Its state, Stop while a turn runs here, and ✕, on the heading's line
    Row {
        anchors.right: parent.right; anchors.rightMargin: 10
        y: 9
        spacing: 4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            rightPadding: 6
            text: pane.busy ? "Starting…" : Status.label(pane.st.kind === "closed" ? "" : pane.st.kind)
            font.family: pane.c.font; font.pixelSize: 12
            color: pane.st.kind === "asking" || pane.st.kind === "permission" ? pane.c.primary : pane.c.dim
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
