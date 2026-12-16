.pragma library
// A conversation's messages as the lines the window draws (#5147), so a channel reads quietly: a day's divider where
// the day changes, the "New" line where the user left off, one person's messages in a row under one name, and joins and
// leaves folded into one quiet line ("otso, lumi and 2 others joined"), and a service's note ("ChanServ: Welcome …") as one. Pure, for lines_test.py.
//
//   build(messages, read, me, gap, named) → [{ type: "day", time } | { type: "new" } | { type: "events", text, own (Chat's own line: its icon) }
//                                     | { type: "msg", from, text, time, kind, head, last, mine, pause, named }], each with its key
// head: the first of a run (its name and time show); last: the last of one (room after it); pause: the first after a
// quiet half hour or more, or of its day (bubbles show the time only there, as a phone does). gap: minutes after which
// the same person starts a new run (5).
// A burst (#5192): IRC has no line breaks, so a reply of many lines (ChanServ's help, a pasted block) comes as one
// message a line; lines from the same sender within BURST of each other are one bubble, their breaks kept. A blank line
// makes no bubble of its own (ChanServ spaces its replies with them); inside a burst it stays, at its end it goes.
// named(text): whether a line names the user (a channel's; none given, none does). Such a line is tinted across its
// row (#5228), so a burst breaks where naming starts or stops: only the lines that name the user are tinted.
// key: a row's own, the same however many lines come after it or pages before it, so the view keeps the row it has
// (ScriptModel's objectProp) instead of building them all anew on each line, which made the conversation hop (#5279):
// a day's is its date, a run's or a note's its first message, a folded line's its first join.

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

const BURST = 3000     // ms between two lines of one reply: a service's come in the same second, a person types slower

// A message's part of a key: its time, who and what (two lines can share a second)
function keyOf(m) {
    return m.time + "|" + (m.from || "") + "|" + m.kind + "|" + (m.text || "").slice(0, 24)
}

function build(messages, read, me, gap, named) {
    const naming = m => !!named && m.from !== me && (m.kind === "msg" || m.kind === "action") && !!named(m.text)
    const out = []
    const most = (gap || 5) * 60000
    let day = null, prev = null, held = [], said = null
    const flush = () => {
        if (held.length) { const t = events(held); if (t) out.push({ type: "events", text: t, key: "ev|" + keyOf(held[0]) }); prev = null }
        held = []
    }
    const close = () => { if (out.length && out[out.length - 1].type === "msg") out[out.length - 1].last = true }
    messages.forEach((m, i) => {
        const at = new Date(m.time)
        if (!day || !sameDay(day, at)) {
            flush(); close()
            out.push({ type: "day", time: m.time, key: "day|" + at.getFullYear() + "-" + (at.getMonth() + 1) + "-" + at.getDate() })
            day = at; prev = null
        }
        if (i === read && read > 0 && read < messages.length) { flush(); close(); out.push({ type: "new", key: "new" }); prev = null }
        if (m.kind === "join" || m.kind === "part") { close(); held.push(m); return }
        // A service's unasked word about the channel (ChanServ's greeting on a join, #5193): a quiet line of its own.
        // Chat's own (a new channel, #5197) has no one it is from
        // has no one it is from, and an icon of its own to stand out from joins: ⓘ, or ! for what is wrong with a line
        // one typed (answer, #5202)
        if (m.kind === "note") {
            flush(); close()
            out.push(m.from ? { type: "events", text: m.from + ": " + m.text, key: "note|" + keyOf(m) }
                            : { type: "events", text: m.text, own: m.answer ? "circle-alert" : "info", key: "note|" + keyOf(m) })
            prev = null; return
        }
        const last = out.length ? out[out.length - 1] : null
        if (!held.length && last && last.type === "msg" && m.kind === "msg" && last.kind === "msg" && prev && prev.from === m.from
                && at - new Date(prev.time) <= BURST && last.named === naming(m)) {
            last.text += "\n" + m.text
            prev = m
            said = m
            return
        }
        if (!m.text.trim() && m.kind === "msg") return
        flush()
        const head = !prev || prev.from !== m.from || at - new Date(prev.time) > most || m.kind === "action" || prev.kind === "action"
        if (head || !said || at - new Date(said.time) > 30 * 60000) close()
        const pause = !said || !sameDay(new Date(said.time), at) || at - new Date(said.time) > 30 * 60000
        out.push({ type: "msg", from: m.from, text: m.text, time: m.time, kind: m.kind, head: head || pause, last: false,
                   mine: m.from === me, pause: pause, named: naming(m), key: "msg|" + keyOf(m) })
        prev = m
        said = m
    })
    flush()
    close()
    for (const o of out) if (o.type === "msg") o.text = o.text.replace(/\s+$/, "")
    // The same line twice (a repeat soju sent): each row's key is still its own
    const seen = {}
    for (const o of out) { const n = seen[o.key] = (seen[o.key] || 0) + 1; if (n > 1) o.key += "~" + n }
    return out
}
