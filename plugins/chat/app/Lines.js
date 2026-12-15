.pragma library
// A conversation's messages as the lines the window draws (#5147), so a channel reads quietly: a day's divider where
// the day changes, the "New" line where the user left off, one person's messages in a row under one name, and joins and
// leaves folded into one quiet line ("otso, lumi and 2 others joined"), and a service's note ("ChanServ: Welcome …") as one. Pure, for lines_test.py.
//
//   build(messages, read, me, gap) → [{ type: "day", time } | { type: "new" } | { type: "events", text }
//                                     | { type: "msg", from, text, time, kind, head, last, mine, pause, top }]
// head: the first of a run (its name and time show); last: the last of one (room after it); pause: the first after a
// quiet half hour or more, or of its day (bubbles show the time only there, as a phone does). gap: minutes after which
// the same person starts a new run (5). top: another message just before it, not a divider (a post's line between).

function sameDay(a, b) {
    return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

function names(list) {
    if (list.length <= 2) return list.join(" and ")
    return list.slice(0, 2).join(", ") + " and " + (list.length - 2) + " others"
}

// Joins and leaves in a row as one line; someone who came and went meanwhile is told once, where they ended
function events(list) {
    const last = {}
    for (const m of list) last[m.from] = m.kind
    const joined = Object.keys(last).filter(n => last[n] === "join")
    const left = Object.keys(last).filter(n => last[n] === "part")
    const parts = []
    if (joined.length) parts.push(names(joined) + " joined")
    if (left.length) parts.push(names(left) + " left")
    return parts.join(" · ")
}

function build(messages, read, me, gap) {
    const out = []
    const most = (gap || 5) * 60000
    let day = null, prev = null, held = [], said = null
    const flush = () => {
        if (held.length) { const t = events(held); if (t) out.push({ type: "events", text: t }); prev = null }
        held = []
    }
    const close = () => { if (out.length && out[out.length - 1].type === "msg") out[out.length - 1].last = true }
    messages.forEach((m, i) => {
        const at = new Date(m.time)
        if (!day || !sameDay(day, at)) { flush(); close(); out.push({ type: "day", time: m.time }); day = at; prev = null }
        if (i === read && read > 0 && read < messages.length) { flush(); close(); out.push({ type: "new" }); prev = null }
        if (m.kind === "join" || m.kind === "part") { close(); held.push(m); return }
        // A service's unasked word about the channel (ChanServ's greeting on a join, #5193): a quiet line of its own
        if (m.kind === "note") { flush(); close(); out.push({ type: "events", text: m.from + ": " + m.text }); prev = null; return }
        flush()
        const head = !prev || prev.from !== m.from || at - new Date(prev.time) > most || m.kind === "action" || prev.kind === "action"
        if (head || !said || at - new Date(said.time) > 30 * 60000) close()
        const pause = !said || !sameDay(new Date(said.time), at) || at - new Date(said.time) > 30 * 60000
        const top = out.length > 0 && out[out.length - 1].type === "msg"
        out.push({ type: "msg", from: m.from, text: m.text, time: m.time, kind: m.kind, head: head || pause, last: false,
                   mine: m.from === me, pause: pause, top: top })
        prev = m
        said = m
    })
    flush()
    close()
    return out
}
