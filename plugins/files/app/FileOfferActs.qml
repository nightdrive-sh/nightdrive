import QtQuick
import qs.kit

// Your yes to what Claude proposes in Files (#5154): Files' own change, `cli.py offer-accept` (lib/chat_apply.py) run
// as Ops.qml runs every change, so its toast's Undo and ⌘Z take it back as one, with Files' other changes. It claims
// each change under the conversation's lock, makes it only while the disk is as the card showed it and never over an
// existing name, and the card says why one wasn't made. A drop is only `files chat drop`: nothing on the disk changes.
// Claude never reaches this: it can only write the proposal.
Item {
    id: acts
    required property var win
    property var command: []
    property string busy: ""                // the proposal under way
    signal done()
    AppCli { id: cli; command: acts.command }

    function drop(offer, which) {
        cli.run(["chat", "drop", offer.id, String(which)], (d, why) => { if (!d) win.say(why, true); acts.done() })
    }
    // items: those of the offer to make: one, or all that wait
    function accept(offer, items) {
        if (busy || !items.length) return
        const open = offer.items.filter(i => i.state === "open")
        const which = items.length === 1 && open.length > 1 ? String(items[0].n) : "all"
        busy = offer.id
        win.ops.run(["offer-accept", offer.id, which], (d, why) => {
            busy = ""
            if (!d) win.say(why, true)
            else {
                const said = d.accepted === 1 ? "Made 1 change" : "Made " + d.accepted + " changes"
                if (d.undo) win.ops.remember({ undo: d.undo }, d.error || said, !!d.error)
                else win.say(d.error || said, !!d.error)
                win.changed(d)
            }
            acts.done()
        })
    }
}
