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
    readonly property int most: 60000       // characters of a query: ids, for one argument (the kernel takes 128 KiB)
    AppCli { id: cli; command: acts.command }

    function settle(offer, state, then) { cli.run(["chat", "settle", offer.id, state], (d, why) => { if (!d) win.say(why, { danger: true }); then() }) }
    function dismiss(offer, then) { settle(offer, "dismissed", then) }
    function write(offer, then) { if (writer.composeProposed(offer)) settle(offer, "accepted", then) }

    // The messages' ids as queries short enough for a command
    function queries(ids) {
        const out = []
        let one = []
        for (const id of ids.map(i => win.mailer.idQuery(i))) {
            if (one.length && one.join(" or ").length + id.length > most) { out.push(one); one = [] }
            one.push(id)
        }
        if (one.length) out.push(one)
        return out.map(q => q.join(" or "))
    }
    // [{ from ("two/INBOX"), query }]: a move is made from one folder at a time
    function jobs(threads) {
        const places = {}
        for (const t of threads) for (const m of t.messages) (places[m.place] = places[m.place] || []).push(m.id)
        const out = []
        for (const p in places) for (const q of queries(places[p])) out.push({ from: p, query: q })
        return out
    }
    function accept(offer, threads, then) {
        if (busy) return
        busy = offer.id
        const mark = offer.action === "read" ? "-unread" : offer.action === "unread" ? "+unread" : ""
        const todo = jobs(threads), undos = [], moved = [], failed = []
        ops.steps.queue(next => {
            const end = () => {
                const count = threads.filter(t => mark ? moved.length : t.messages.some(m => moved.some(q => q.indexOf(win.mailer.idQuery(m.id)) >= 0))).length
                const many = count + (count === 1 ? " thread" : " threads")
                const said = mark ? "Marked " + many + (mark === "-unread" ? " read" : " unread")
                           : (offer.action === "archive" ? "Archived " : "Moved ") + many + (offer.action === "archive" ? "" : " to " + (offer.to === "INBOX" ? "Inbox" : offer.to))
                if (undos.length) ops.steps.push({ text: said, undo: ops.steps.all(undos) })
                if (failed.length) win.say((undos.length ? said + ", but not all: " : "Not done: ") + failed[0], { danger: true })
                else win.say(said + "   ⌘Z undoes")
                win.reload(true)
                busy = ""
                // Nothing done: the card stays, to try again
                if (undos.length) settle(offer, "accepted", then); else then()
                next()
            }
            const go = i => {
                if (i === todo.length) { end(); return }
                const j = todo[i]
                const did = (why, query, back) => {
                    if (why) failed.push(why)
                    if (query) { moved.push(query); undos.push(back) }
                    go(i + 1)
                }
                if (mark) {
                    const back = mark === "-unread" ? "+unread" : "-unread"
                    win.mailer.tag([mark], j.query, ok => did(ok ? "" : ops.untagged, ok ? j.query : "",
                                   done => win.mailer.tag([back], j.query, ok => done(ok ? "" : ops.untagged))))
                    return
                }
                const at = j.from.split("/"), dir = at.pop(), to = offer.action === "archive" ? "Archive" : offer.to
                ops.moveIds(to, j.query, [j.from], (why, ids) => did(why, ids, done => ops.moveIds(dir, ids, [at.concat([to]).join("/")], w => done(w))))
            }
            go(0)
        })
    }
}
