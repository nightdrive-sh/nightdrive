.pragma library
// ⌘K's menu (#5208), as Tasks' JumpMenu: a switch to another channel or conversation with one person, by typing a
// few letters of its name. Pure: the rows and their order, tested in node (jump_test.py).

// convs: [{ id, name, person, networkName, unread, mentions, last }], last a line's ISO time ("" none). The ones with
// something unread first, those naming the user before the rest, then the most recent: where one is likely going.
// open: the id open now, last of all, as a jump there goes nowhere. The count is the sidebar's badge's: the lines
// naming the user where there are some, else all unread (ChatRow)
function rows(convs, open) {
    const count = c => c.mentions > 0 ? c.mentions : c.unread
    const rank = c => c.id === open ? 3 : c.mentions > 0 ? 0 : c.unread > 0 ? 1 : 2
    return convs.slice()
        .sort((a, b) => rank(a) - rank(b) || (b.last || "").localeCompare(a.last || ""))
        .map(c => ({ text: c.name, id: c.id, glyph: c.person ? "user" : "hash", loud: c.mentions > 0,
                     detail: c.networkName + (count(c) > 0 ? "  ·  " + count(c) : "") }))
}

// The text typed matching no row (AppMenu's filter: a part of the name): a last row to look for it in Find a channel,
// which joins it, or starts it where no one has (#5197). Nothing while a row matches: ⏎ goes there
function finding(q, items) {
    const w = q.trim().toLowerCase()
    if (!w || items.some(i => i.text.toLowerCase().includes(w))) return []
    return [{ text: "Find “" + q.trim() + "”…", glyph: "search", find: q.trim(), detail: "Find a channel" }]
}
