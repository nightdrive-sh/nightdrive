import QtQuick
import qs.kit

// Your yes to what Claude proposes (#5133): the threads' messages archived, moved or marked as Mail's own keys do it, one step
// of ⌘Z (Steps.qml), and a reply opened in the writing window. Only the messages the card was made of (their ids): what has
// come into a thread since stays where it is. Claude never reaches this: it can only make the card (lib/chat_offer.py).
Item {
    id: acts
    required property var win
    required property var ops               // Actions.qml
    required property var writer            // Writing.qml
    property var command: []
    property string busy: ""                // the proposal under way
    AppCli { id: cli; command: acts.command }

    signal done()
    function settle(offer, state) { cli.run(["chat", "settle", offer.id, state], (d, why) => { if (!d) win.say(why, { danger: true }); done() }) }
    function drop(offer) { settle(offer, "dismissed") }

    // [{ from ("two/INBOX"), ids }]: a move is made from one folder at a time
    function jobs(threads) {
        const places = {}
        for (const t of threads) for (const m of t.messages) (places[m.place] = places[m.place] || []).push(m.id)
        return Object.keys(places).map(p => ({ from: p, ids: places[p] }))
    }
    function accept(offer, threads) {
        if (offer.action === "reply") { if (writer.composeProposed(offer)) settle(offer, "accepted"); return }
        if (busy) return
        busy = offer.id
        const mark = offer.action === "read" ? "-unread" : offer.action === "unread" ? "+unread" : ""
        const todo = jobs(threads), undos = [], moved = new Set(), failed = []
        ops.steps.queue(next => {
            const end = () => {
                const count = threads.filter(t => t.messages.some(m => moved.has(m.id))).length
                const many = count + (count === 1 ? " thread" : " threads")
                const said = mark ? "Marked " + many + (mark === "-unread" ? " read" : " unread")
                           : (offer.action === "archive" ? "Archived " : "Moved ") + many + (offer.action === "archive" ? "" : " to " + (offer.to === "INBOX" ? "Inbox" : offer.to))
                if (undos.length) ops.steps.push({ text: said, undo: ops.steps.all(undos) })
                if (failed.length) win.say((undos.length ? said + ", but not all: " : "Not done: ") + failed[0], { danger: true })
                else win.say(said + "   ⌘Z undoes")
                win.reload(true)
                busy = ""
                // Nothing done: the card stays, to try again
                if (undos.length) settle(offer, "accepted"); else done()
                next()
            }
            const go = i => {
                if (i === todo.length) { end(); return }
                const j = todo[i]
                const did = (why, ids, back) => {
                    if (why) failed.push(why)
                    if (ids) { ids.forEach(id => moved.add(id)); undos.push(back) }
                    go(i + 1)
                }
                if (mark) {
                    const back = mark === "-unread" ? "+unread" : "-unread"
                    win.mailer.tagIds([mark], j.ids, ok => did(ok ? "" : ops.untagged, ok ? j.ids : null,
                                   done => win.mailer.tagIds([back], j.ids, ok => done(ok ? "" : ops.untagged))))
                    return
                }
                const at = j.from.split("/"), dir = at.pop(), to = offer.action === "archive" ? "Archive" : offer.to
                ops.moveIds(to, j.ids, [j.from], (why, ids) => did(why, ids, done => ops.moveIds(dir, ids, [at.concat([to]).join("/")], w => done(w))))
            }
            go(0)
        })
    }
}
