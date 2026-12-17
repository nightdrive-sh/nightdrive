.pragma library
// The order of Find a channel's rows (FindView), and where Enter goes as one types. Pure, tested in node
// (findorder_test.py).
// #5223: "pulina" put "#pulina: Join it on Libera, or start it" on top, and #pulina on QuakeNet (102 people) only under
// it, so Enter made an empty #pulina on Libera. A channel of exactly the name typed, found in the directory on any
// network, now comes first and takes Enter; starting one of that name on one's own networks stays below it, a line
// each.

// text: what was typed; name: the channel's name made of it ("" none, ChannelName.js); starts: the rows to join or
// start it (FindView's, the networks where the directory hasn't it); found: the directory's channels, the biggest first. → { rows, first }: first is Enter's row
function arrange(text, name, starts, found) {
    const low = (name || "").toLowerCase()
    const exact = low ? found.filter(r => r.name.toLowerCase() === low) : []
    if (exact.length) {
        const rest = found.filter(r => exact.indexOf(r) < 0)
        return { rows: exact.concat(starts.map(s => Object.assign({}, s, { kind: "also" }))).concat(rest), first: 0 }
    }
    // The biggest channel whose name has the word, when there is one (a word half typed, "hypr", mustn't start #hypr);
    // that row itself, not the first found: one found by its topic alone may come before it (⌘K's Find, #5208)
    const q = (text || "").trim().toLowerCase().replace(/^[#&]+/, "")
    const at = q ? found.findIndex(r => r.name.toLowerCase().indexOf(q) >= 0) : -1
    return { rows: starts.concat(found), first: starts.length && at >= 0 ? starts.length + at : 0 }
}
