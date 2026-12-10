import QtQuick
import qs.kit

// What is written to the open task's session from its page (Thread's field) and the answers on its question card,
// each shown in the thread at once by the outbox (#3926): faint until the session has it, Queued while a turn runs,
// red with Retry when it didn't go. shell.qml reads the thread and the runs again when told (sent, answered).
Item {
    id: talk
    required property var app             // shell.qml's window: openTask, openId, states, lines
    required property var cli
    required property var toast
    readonly property alias outbox: box
    signal sent()                         // a message went: the thread, the tasks and the runs change
    signal answered()                     // Allow, Deny or answers went: the runs change

    ClaudeOutbox { id: box }

    function send(text) {
        const t = app.openTask, st = app.states[t.id] || {}
        // While Claude's question waits, what is written answers it (as an option written in), rather than waiting
        // in a queue behind the question it can't get past (Jari, #3885); the card has no Skip since. One text
        // isn't each of several questions' answer: Claude gets it as your words, in their place (#3929)
        const ask = st.ask
        if (ask && ask.tool === "AskUserQuestion") {
            const asked = (ask.input || {}).questions || []
            // The question shown is the one answered: by now it may ask another (#4705)
            if (asked.length === 1) permit(true, [text], "", ask.id || "")
            else permit(false, [], text, ask.id || "")
            return
        }
        const id = box.add(t.id, text, app.lines)
        cli.run(["say", "--json"].concat(st.address ? ["--address", st.address] : []).concat(["--", t.id, text]),
                (d, err) => {
                    if (!d) { box.set(t.id, id, "failed", err); return }
                    box.set(t.id, id, d.queued ? "queued" : "sent")
                    if (d.reopened) toast.show("Opened #" + d.number + " again")    // a done task's (#4015)
                    talk.sent()
                })
    }
    // A queued message changed in its place (↑ in the field, #4052; runs.replace_queued); text "" takes it away.
    // When the session had taken it already, the new words go as a message of their own (work.say)
    function edit(old, text) {
        const t = app.openTask, st = t ? app.states[t.id] || {} : {}
        if (!t) return
        box.edit(t.id, old, text, app.lines)
        cli.run(["say", "--json", "--replace=" + old].concat(st.address ? ["--address", st.address] : [], ["--", t.id, text]),
                (d, err) => {
                    // Failed: the new words come back to the field (#4773)
                    if (!d) { box.editLost(t.id, old, text); toast.show(err, { danger: true }); return }
                    if (!d.replaced) {
                        box.unedit(t.id, old, text)
                        box.set(t.id, box.add(t.id, text, app.lines), d.queued ? "queued" : "sent")
                        toast.show("It had gone to the session already: sent as a new message")
                    }
                    talk.sent()
                })
    }
    // chosen: the answers to a question Claude asks (AskUserQuestion), one per question, which allow it; said:
    // what was written in their place, which goes with deny and Claude reads (permit.py), shown as a message
    // request: the id of the ask answered (ClaudePermit), refused once it asks another (runs.answer, #4705)
    function permit(allow, chosen, said, request) {
        const t = app.openTask
        if (!t) return
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer=" + a)    // = : an answer may begin with -
        if (said) answers.push("--say=" + said)
        if (request) answers.push("--request=" + request)
        const id = said ? box.add(t.id, said, app.lines, { said: true, request: request })
                 : chosen && chosen.length ? box.answer(t.id, app.lines, (app.states[t.id] || {}).ask, chosen, request) : 0
        cli.run(["permit", "--json"].concat(answers, ["--", t.id, (allow === "session" ? "session" : allow ? "allow" : "deny")]), (d, err) => {
            if (!d) {
                box.answerLost(t.id)            // the card's buttons work again (#4773)
                if (id) box.set(t.id, id, "failed", err)
                else toast.show(err, { danger: true })
                return
            }
            if (id) box.set(t.id, id, "sent")
            else toast.show((allow === "session" ? "Allowed for this session: " : allow ? "Allowed: " : "Denied: ") + d.tool)
            talk.answered()
        })
    }
    function retry(line) {
        const again = box.again(app.openId, line)
        // An answer goes again to the ask it was written for, never to the one waiting now (#4705)
        if (again.chosen) permit(true, again.chosen, "", again.request)
        // Words written for a question: to it, refused if another waits by now; with none waiting, a message
        else if (again.said && (app.states[app.openId] || {}).ask) permit(false, [], again.text, again.request)
        else send(again.text)
    }
}
