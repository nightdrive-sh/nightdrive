import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A project's own project manager beside its tasks (#3886, lib/pm.py): its Claude session's conversation (Thread),
// what it is doing, Stop while it works (the head's toggle and ⇧M show or hide it). What is written goes to it as on
// a task's page: the first line starts it, with the PM's prompt before it, in the project's folder (none asks for
// one, as Do task does); or Start in the empty pane, a session that first reviews where the project stands (#3961). Its data is its own (`tasks pm show`), read here, so shell.qml only places it.
// With several Claude accounts its own shows on the heading's line (#3939): before it has a session, the one it will
// start on (the project's default), which a click changes; after, the one it is on, which stays.
// So its ⋯ has New session (#3940): the one it has ends, kept among its earlier ones (Undo in the toast, or the menu's
// Earlier sessions, takes one up again), and the pane is empty again, its account to pick; the next line written starts
// a new session, which is told where the project stands (lib/pm_brief.py). And End session (#4041): the same end, kept
// among the earlier ones, but the pane goes back to Start and the sessions bar's tile goes; a running turn is stopped
// with it only once the user says so (endAsk).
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
    property string picked: ""            // the Claude account picked for a new session; "": the project's default
    readonly property bool picksAccount: (info.accounts || []).length > 1 && !info.session
    readonly property string account: picksAccount && picked ? picked : info.account || ""
    property alias draft: thread.draft    // ViewKeep (#4011)
    // Every project's message written and not sent, each kept with its own (ClaudeThread.drafts, #4764)
    readonly property var drafts: thread.allDrafts
    function keepDrafts(all) { thread.keepDrafts(all) }
    function addDrafts(saved) { thread.addDrafts(saved) }       // the last window's (ViewKeep, #5048)
    readonly property alias sending: outbox
    readonly property bool typing: thread.typing    // and the keys in its field, with the cursor (#4176)
    property alias cursor: thread.cursor
    readonly property bool inUse: thread.inUse || thread.unsent     // a window that narrows keeps it in sight (#6339)
    signal changed()                      // a turn started or stopped: the window reads its runs again
    signal undoAdded(var sids)            // Undo on the thread's card of tasks it added (AddedCard, #4481)

    function focusField() { thread.focusField() }
    // Text dragged onto the pane (TextDrop, #4290): a mail from Mail's list goes into its message, to be asked about
    function insertText(text) { thread.insertText(text) }
    function takeFiles(paths) { return thread.takeFiles(paths) }
    // m: its question card when one waits (#3947), else the field (↓ from the card goes there too)
    function focusForward() { thread.focusForward(); if (readFor !== listId) asked = "forward" }
    // A key pressed before the first read has come (the pane is made by it, #6050): done again once it has
    property string asked: ""
    onReadForChanged: if (asked && readFor === listId) Qt.callLater(() => {
        const what = asked
        asked = ""
        if (what === "start") startKey()
        else if (what && typing && draft === "") thread.focusForward()
    })
    function threadToEnd() { thread.toEnd() }      // ⌘End (#4948)
    function letGo(scenePoint) { thread.letGo(scenePoint) }
    function read() {
        const id = listId
        if (!id) { info = {}; return }
        cli.run(["pm", "--json", "show", "--", id], d => {
            if (listId === id) readFor = id     // read, or failed: the pane says what it has
            if (d) outbox.seen(id, d.thread || [])
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            if (!d || listId !== id || JSON.stringify(d) === JSON.stringify(info)) return
            taking = true
            info = d
            taking = false
        })
    }
    // The project whose first read has come: until then the turning mark (#5060), not "No Project Manager yet." and
    // Start over a manager that has a session
    property string readFor: ""
    onListIdChanged: { info = {}; readFor = ""; asked = ""; picked = ""; read() }
    // The project's account changed in its menu (#4912): a pane with no session yet starts on the new one, not on one
    // picked here before, and shows it now
    function accountSet() { picked = ""; read() }
    // While it shows, the window too (closing only hides it, #3967): its turns come in as written. Between them only
    // what `tasks pm` or another app does to its session can change, which touches no task's file: once a minute (#5776)
    readonly property bool live: Status.threadLive(st)
    readonly property bool shows: visible && app.visible
    onShowsChanged: if (shows) read()       // what was written while hidden
    Timer { interval: pane.live ? 3000 : 60000; repeat: true; running: pane.shows; onTriggered: pane.read() }
    // A turn's start and end, and a terminal's last line, as a task's page (PageReads.turn, #4769). Not as the pane's own
    // read brings them
    property bool taking: false
    readonly property string turn: live + Status.turnMark(st)
    onTurnChanged: if (!taking && shows && info.session) Qt.callLater(read)
    // A change of the tasks may be its session's
    Connections { target: pane.app; function onTasksChanged() { if (pane.shows) pane.read() } }

    // forId: the project it was written for, when sent again after its folder was asked (#4764): the pane may show
    // another by then, whose question, address and account aren't this one's
    function send(text, forId) {
        const id = forId || listId, here = id === listId
        const name = here ? view.name || "" : ((app.lists || []).find(l => l.id === id) || {}).name || ""
        // While its question waits, what is written answers it, as on a task's page (shell.qml send)
        const ask = here ? st.ask : null
        if (ask && ask.tool === "AskUserQuestion") {
            const asked = (ask.input || {}).questions || []
            // The question shown is the one answered: by now it may ask another (#4705)
            if (asked.length === 1) permit(true, [text], "", ask.id || "")
            else permit(false, [], text, ask.id || "")
            return
        }
        busy = true
        // In the thread at once, faint until it has it, Queued while a turn runs, red if it didn't go (#3926)
        const sent = outbox.add(id, text, here ? info.thread || [] : [])
        const acct = here && picksAccount && picked ? ["--account", picked] : []
        const address = here ? st.address : ""
        cli.run(["pm", "--json"].concat(address ? ["--address", address, "--session", info.session] : [], acct, ["--", "say", id, text]),
                (d, err) => {
                    busy = false
                    if (d) {
                        outbox.set(id, sent, d.queued ? "queued" : "sent")
                        read(); changed()
                        return
                    }
                    outbox.set(id, sent, "failed", err)
                    // No folder yet: the line stays in its thread, failed with Retry, while the folder is asked; once
                    // one is set it goes again, to this project's manager whatever the pane shows by then (#4764)
                    if (/no folder/.test(err)) app.askFolder(id, name, () => { outbox.drop(id, sent); send(text, id) })
                })
    }
    // A queued message changed in its place (↑ in the field, #4052), as on a task's page (TaskTalk.edit)
    function edit(old, text) {
        const id = listId
        outbox.edit(id, old, text, info.thread || [])
        cli.run(["pm", "--json"].concat(st.address ? ["--address", st.address, "--session", info.session] : [], ["--replace=" + old, "--", "say", id, text]),
                (d, err) => {
                    // Failed: the new words come back to the field (#4773)
                    if (!d) { outbox.editLost(id, old, text); toast.show(err, { danger: true }); return }
                    if (!d.replaced) {
                        outbox.unedit(id, old, text)
                        outbox.set(id, outbox.add(id, text, info.thread || []), d.queued ? "queued" : "sent")
                        toast.show("It had gone to the session already: sent as a new message")
                    }
                    read(); changed()
                })
    }
    // Start in the empty pane (#3961): a session with no line of the user's, whose first turn (pm.py's OPENING) reviews
    // where the project stands and waits for the user before it starts anything
    // forId: as send's, Start again once the folder asked for is set: this project's, not the one shown then (#4764)
    function begin(forId) {
        const id = forId || listId, here = id === listId
        const name = here ? view.name || "" : ((app.lists || []).find(l => l.id === id) || {}).name || ""
        busy = true
        const acct = here && picksAccount && picked ? ["--account", picked] : []
        cli.run(["pm", "--json"].concat(acct, ["--", "start", id]), (d, err) => {
            busy = false
            if (d) { read(); changed(); return }
            if (/no folder/.test(err)) app.askFolder(id, name, () => begin(id))
            else toast.show(err, { danger: true })
        })
    }
    // ⇧S in the project's list (#4039): Start while the pane is empty, as its button; with a session, where to write
    function startKey() {
        if (busy) return
        if (readFor !== listId) { asked = "start"; return }     // still reading what it has
        if (pane.info.session === undefined) return
        if (pane.info.session) toast.show((view.name || "The project") + "'s Project Manager has a session: m writes to it")
        else begin()
    }
    // request: the id of the ask answered (ClaudePermit), refused once it asks another (runs.answer, #4705)
    function permit(allow, chosen, said, request) {
        const id = listId
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer=" + a)    // = : an answer may begin with -
        if (said) answers.push("--say=" + said)
        if (request) answers.push("--request=" + request)
        const sent = said ? outbox.add(id, said, info.thread || [], { said: true, request: request })
                   : chosen && chosen.length ? outbox.answer(id, info.thread || [], st.ask, chosen, request) : 0
        cli.run(["pm", "--json"].concat(answers, ["--", "permit", id, (allow === "session" ? "session" : allow ? "allow" : "deny")]), (d, err) => {
            if (sent) outbox.set(id, sent, d ? "sent" : "failed", err)
            else if (!d) toast.show(err, { danger: true })
            if (!d) outbox.answerLost(id)       // the card's buttons work again (#4773)
            changed()
        })
    }
    function retry(line) {
        const again = outbox.again(listId, line)
        // An answer goes again to the ask it was written for, never to the one waiting now (#4705)
        if (again.chosen) permit(true, again.chosen, "", again.request)
        // Words written for a question: to it, refused if another waits by now; with none waiting, a message
        else if (again.said && st.ask) permit(false, [], again.text, again.request)
        else send(again.text)
    }
    ClaudeOutbox { id: outbox }
    AppMenu {
        id: accountMenu
        c: pane.c
        title: "Claude account"
        onPicked: item => pane.picked = item.act
    }
    // ⋯: New session while it has one, and its earlier sessions (read now: each one's last line is its transcript's)
    function openMenu(anchor) {
        const id = listId
        const items = info.session ? [{ text: "New session…", act: "new", glyph: "plus" },
                                      { text: "End session", act: "end", glyph: "circle-x" }] : []
        if (!info.earlier) { if (items.length) moreMenu.open(anchor, items); return }
        cli.run(["pm", "--json", "--", "earlier", id], (d, err) => {
            if (listId !== id) return
            if (!d) { toast.show(err, { danger: true }); return }
            moreMenu.open(anchor, items.concat(d.sessions.map(r => ({
                section: "Earlier sessions", act: "back", session: r.session, glyph: "history",
                text: r.last || "Nothing said", detail: (r.account ? r.account + " · " : "") + ended(r.ended) }))))
        })
    }
    // "2026-11-30T10:48" the region's way: "30.11. 10:48"
    function ended(at) {
        return at ? Regional.format(at.slice(0, 10), "day") + " " + Regional.time(at.slice(11, 16)) : ""
    }
    function newSession() {
        const id = listId, old = info.session
        cli.run(["pm", "--json", "--", "new", id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            picked = ""
            info = {}
            read()
            focusField()
            toast.show("Session ended: what you write starts a new one", { action: "Undo", run: () => back(id, old) })
        })
    }
    // End session (#4041): at once when nothing runs, else after endAsk
    property bool endAsking: false
    function endSession(stopping) {
        if (!stopping && st.running) { endAsking = true; return }
        const id = listId, old = info.session, name = view.name || "The project"
        cli.run(["pm", "--json"].concat(stopping ? ["--stop"] : [], ["--", "end", id]), (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            picked = ""
            if (listId === id) { info = {}; read() }
            changed()                     // its tile leaves the sessions bar with the window's next read of the runs
            toast.show(name + "'s Project Manager ended" + (d.stopped ? ", its turn stopped" : ""),
                       { action: "Undo", run: () => back(id, old) })
        })
    }
    AppConfirm {
        id: endAsk
        // Over the whole window, as the window's other questions
        parent: pane.app.contentItem
        z: 1000
        c: pane.c
        visible: pane.endAsking
        question: "End " + (pane.view.name || "the project") + "'s Project Manager?"
        detail: "It is working on a turn: ending the session stops it. Earlier sessions under ⋯ take it up again."
        action: "End session"
        glyph: "circle-x"
        onAnswered: ok => {
            pane.endAsking = false
            if (ok) pane.endSession(true)
            pane.app.keysBack()
        }
    }
    function back(id, sid) {
        cli.run(["pm", "--json", "--", "back", id, sid], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            if (listId === id) { info = {}; read() }
            changed()
        })
    }
    AppMenu {
        id: moreMenu
        c: pane.c
        title: (pane.view.name || "") + " PM"
        menuWidth: 380
        onPicked: item => {
            if (item.act === "new") pane.newSession()
            else if (item.act === "end") pane.endSession(false)
            else if (item.act === "back") pane.back(pane.listId, item.session)
        }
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
        title: "Project Manager"
        lines: outbox.merged(pane.listId, pane.info.thread || [])
        loading: pane.listId !== "" && pane.readFor !== pane.listId
        tasks: pane.app.tasks
        tasksAt: pane.app.tasksAt
        kind: pane.st.kind
        // Working as the thread's last line, as on a task's page (#4048); its heading no longer says it
        working: pane.st.kind === "working"
        hasSession: !!pane.info.session
        // After New or End session (#3940, #4041): Start or the next line begins one, told where the project stands
        emptyTitle: hasSession ? "It has said nothing yet." : pane.info.earlier ? "No session now" : "No Project Manager yet."
        // A line or two (#4039): what Start does; writing instead is the field's hint below
        emptyText: hasSession ? ""
            : pane.info.earlier ? "Start it, or write to it: it is told where " + (pane.view.name || "the project")
                                  + " stands. The earlier sessions are under ⋯."
            : "It reviews where " + (pane.view.name || "the project") + " stands, then starts the tasks' sessions and follows them."
        hint: hasSession ? "Message the Project Manager…" : "Message it: starts the Project Manager…"
        // Start (#3961): a session without a line written, which begins with a review of where the project stands
        startLabel: "Start"
        startKey: "⇧S"                    // TaskKeys: ⇧S in the project's list (#4039, #4244: s selects)
        starting: pane.busy
        onStart: pane.begin()
        // A picture pasted for it is kept in Tasks' own folder for the project (lib/paste.py, #3937)
        toast: pane.toast
        pasteWhere: pane.listId ? ["--list", pane.listId] : []
        ask: pane.st.ask || null
        onSend: text => pane.send(text)
        onEdit: (old, text) => pane.edit(old, text)
        where: pane.listId
        upLeaves: true                    // ↑ in its empty field: back to the list, as ↓ past its last task came (#5397)
        outbox: outbox
        onRetry: line => pane.retry(line)
        onDiscard: line => outbox.discard(pane.listId, line)
        onOpenNumber: n => pane.app.openNumber(n)
        // The card of tasks it added (AddedCard, #4481): Do task as the list's ⇧⏎, Undo through the window's steps
        onDoNumber: n => { const t = pane.app.tasks.find(x => x.number === n); if (t) pane.app.work.start("do", t) }
        onUndoAdded: sids => pane.undoAdded(sids)
        onLeave: pane.app.keysBack()
        onAnswered: (allow, chosen, request) => pane.permit(allow, chosen, "", request)
    }
    // Its state, Stop while a turn runs here and ⋯, on the heading's line; no ✕: the head's toggle and ⇧M hide it (#4402)
    Row {
        anchors.right: parent.right; anchors.rightMargin: 10
        y: 9
        spacing: 4
        // Its Claude account: a choice before it has a session, the one it stays on after
        AppButton {
            id: accountButton
            anchors.verticalCenter: parent.verticalCenter
            visible: pane.account !== "" && (pane.info.accounts || []).length > 1 && !pane.busy
            c: pane.c
            quiet: true
            glyph: "bot"
            label: pane.account
            tip: pane.picksAccount ? "The Claude account it starts on" : "Its Claude account: the session stays on it"
            tipAlign: "right"
            onClicked: if (pane.picksAccount) accountMenu.open(accountButton, (pane.info.accounts || []).map(
                n => ({ text: n, act: n, glyph: n === pane.account ? "check" : "bot" })))
        }
        // The list's mark and colours (#3935) for its other states; Working is the thread's last line (#4048)
        StatusMark {
            anchors.verticalCenter: parent.verticalCenter
            visible: !pane.busy && stateLabel.text !== "" && pane.st.kind !== "working"
            c: pane.c
            kind: pane.st.kind
        }
        Text {
            id: stateLabel
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            leftPadding: 2; rightPadding: 6
            text: pane.busy ? "Starting…"
                : [Status.labelWith(pane.st, pane.st.kind === "closed" || pane.st.kind === "working" ? "" : pane.st.kind),
                   pane.st.kind === "background" ? Status.duration(pane.st.since, now) : ""].filter(x => x).join(" · ")
            property double now: Date.now()     // for how long it has waited (#6345)
            Timer { interval: 10000; repeat: true; triggeredOnStart: true; running: pane.shows && pane.st.kind === "background"; onTriggered: stateLabel.now = Date.now() }
            font.family: pane.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: pane.busy ? pane.c.dim : pane.st.kind === "asking" ? pane.c.danger
                 : pane.st.kind === "permission" ? pane.c.warning : pane.st.kind === "background" ? pane.c.dim : pane.c.primary
        }
        AppIconButton {
            c: pane.c
            // and while it only runs a command in the background between turns (#4009): Stop ends that
            visible: pane.st.running || (pane.st.background || []).length > 0
            glyph: "square-stop"; glyphSize: 14
            tip: pane.st.running ? "Stop" : "Stop what runs in the background"
            tipAlign: "right"
            onClicked: pane.stop()
        }
        AppIconButton {
            id: more
            c: pane.c
            visible: !!pane.info.session || !!pane.info.earlier
            glyph: "ellipsis"; glyphSize: 16
            onClicked: pane.openMenu(more)
        }
    }
}
