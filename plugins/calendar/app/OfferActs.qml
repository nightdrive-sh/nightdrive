import QtQuick
import qs.kit

// Your yes to what Claude proposes (#5132): each change made with the calendar's own command, as lib/chat_offer.py wrote
// it down (run: `calendar add`, `edit` with the event as the card showed it, `delete --check`), so the sync, a read-only
// calendar's refusal and a changed event's are those of any change. A change in a shared calendar asks every time,
// first (the window's AppConfirm). What was made is one Undo in the toast (⌘Z): `delete` an added event, `restore` a
// moved or removed one, the last made first. Claude never reaches this: it can only write the proposal.
Item {
    id: acts
    required property var win
    property var command: []
    property string busy: ""                // the proposal under way
    property var last: []                   // the last accept's undos, for its toast's Undo (⌘Z while it shows)
    function undoLast() { if (!last.length || busy) return false; const u = last; last = []; undo(u); return true }
    signal done()
    AppCli { id: cli; command: acts.command }

    // made: the event an add made ({calendar, uid}, as `calendar add` answered), its card in the conversation (#5471)
    function settle(offer, which, state, then, made) {
        const event = made && made.calendar && made.uid ? [made.calendar, made.uid] : []
        cli.run(["chat", "settle", offer.id, String(which), state].concat(event), (d, why) => { if (!d) win.say(why, false, true); if (then) then() })
    }
    function drop(offer, which) { settle(offer, which, "dropped", () => acts.done()) }

    // items: those of the offer to make, in order. The shared ones are asked about first, all in one question
    function accept(offer, items) {
        if (busy || !items.length) return
        const shared = items.filter(i => i.shared)
        if (!shared.length) { make(offer, items); return }
        const names = [...new Set(shared.map(i => i.action === "move" && i.to.calendar !== i.calendar ? i.calendar_name + ", " + i.to.calendar_name : i.calendar_name))]
        win.confirm((shared.length === 1 ? "“" + shared[0].title + "”: others see " : shared.length + " of these: others see ") + names.join(", ") + ".",
                    "Accept", ok => { if (ok) make(offer, items) })
    }
    function undoOf(item, r) {
        if (item.action === "add") return { argv: ["delete", "--json", "--check", r.calendar, r.uid], stdin: { title: r.title, start: r.start } }
        return r.undo ? { argv: ["restore", "--json", r.undo] } : null
    }
    function make(offer, items) {
        busy = offer.id
        const undos = [], failed = []
        let made = 0, unsynced = false
        const go = i => {
            if (i === items.length) { finish(offer, made, undos, failed, unsynced); return }
            const it = items[i]
            // Claimed first, under the tools' lock: a change replaced, dropped or made meanwhile (a card not yet read
            // again, a second press) is made by no one
            cli.run(["chat", "settle", offer.id, String(it.n), "accepting"], (claim, why) => {
                if (!claim || !claim.settled) { failed.push(it.title + ": " + (why || "answered already, or replaced")); go(i + 1); return }
                cli.run(it.run.argv, (r, why2) => {
                    if (!r) { failed.push(it.title + ": " + why2); settle(offer, it.n, "open", () => go(i + 1)); return }
                    made++
                    if (r.synced === false) unsynced = true
                    const u = undoOf(it, r)
                    if (u) undos.unshift(u)
                    settle(offer, it.n, "accepted", () => go(i + 1), it.action === "add" ? r : null)
                }, JSON.stringify(it.run.stdin))
            })
        }
        go(0)
    }
    function finish(offer, made, undos, failed, unsynced) {
        busy = ""
        last = undos
        win.reload()
        const said = (made === 1 ? "Made 1 change" : "Made " + made + " changes") + (unsynced ? ". The next sync takes it to the server." : "")
        if (failed.length) win.say((made ? said + ", not all: " : "Not made: ") + failed[0], true, true)
        else win.say(said, false, false, undos.length ? "Undo" : undefined, undos.length ? () => undoLast() : undefined)
        acts.done()
    }
    function undo(undos) {
        let back = 0
        const failed = []
        const go = i => {
            if (i === undos.length) {
                win.reload()
                win.say(failed.length ? "Not all taken back: " + failed[0] : back === 1 ? "Taken back" : "Taken back: " + back + " changes", false, failed.length > 0)
                return
            }
            cli.run(undos[i].argv, (r, why) => { if (r) back++; else failed.push(why); go(i + 1) },
                    undos[i].stdin ? JSON.stringify(undos[i].stdin) : undefined)
        }
        go(0)
    }
}
