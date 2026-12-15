.pragma library
// The people panel's groups (#5202, after Rolle's Lobby: the idea only): Ops, Talking now, Earlier today, Here and
// Away, each with its count and only when it has someone, and beside each name how long since they last spoke in the
// channel (now, 5 min, 2h, yesterday), from the lines Chat has (soju's latest history and what came since).
// An operator is under Ops even when away (the name quieter there); away beats talking, as away-notify is said on purpose.

const HOUR = 3600 * 1000

// lines [{ from, time (ISO), kind }] → { nick in lower case: ms of their latest msg or action }
function lastSpoken(lines) {
    const out = {}
    for (const m of lines || []) {
        if ((m.kind !== "msg" && m.kind !== "action") || !m.from || !m.time) continue
        const t = Date.parse(m.time)
        const k = m.from.toLowerCase()
        if (!isNaN(t) && !(out[k] >= t)) out[k] = t
    }
    return out
}

function startOfDay(now) {
    const d = new Date(now)
    d.setHours(0, 0, 0, 0)
    return d.getTime()
}

// Short, for a column at the row's right: "now" under a minute, "5 min", "2h" (today, or within 12 hours),
// "yesterday", then days ("3d") and, past a month, nothing (that long ago tells nothing in a channel's panel)
function label(t, now) {
    if (!t) return ""
    const ago = Math.max(0, now - t)
    if (ago < 60 * 1000) return "now"
    if (ago < HOUR) return Math.floor(ago / 60000) + " min"
    const today = startOfDay(now)
    if (t >= today || ago < 12 * HOUR) return Math.floor(ago / HOUR) + "h"
    if (t >= today - 24 * HOUR) return "yesterday"
    const days = Math.round((today - startOfDay(t)) / (24 * HOUR))
    return days <= 30 ? days + "d" : ""
}

function byName(a, b) {
    const x = a.nick.toLowerCase(), y = b.nick.toLowerCase()
    return x < y ? -1 : x > y ? 1 : 0
}
function byLatest(a, b) { return (b.last || 0) - (a.last || 0) || byName(a, b) }

// people [{ nick, here, op, self, was }] (was: names had before a /nick), lines as lastSpoken's, now (ms), me: one's usual name, under which one's own lines
// come even where the network calls one otherwise (aurora_, #5158) → the panel's rows: { head, count } before each group,
// then { nick, here, op, last, ago } (last: ms or 0, ago: its label)
function rows(people, lines, now, me) {
    const spoke = lastSpoken(lines)
    const hour = now - HOUR, today = startOfDay(now)
    const groups = { ops: [], now: [], today: [], here: [], away: [] }
    for (const p of people || []) {
        const own = p.self && me ? spoke[me.toLowerCase()] || 0 : 0
        // Lines keep the name they came under: after a /nick the time is under the names had before (was, #5203)
        const last = (p.was || []).reduce((t, n) => Math.max(t, spoke[n.toLowerCase()] || 0),
                                          Math.max(spoke[p.nick.toLowerCase()] || 0, own))
        const r = { nick: p.nick, here: !!p.here, op: !!p.op, last: last, ago: label(last, now) }
        const g = r.op ? "ops" : !r.here ? "away" : last >= hour ? "now" : last >= today ? "today" : "here"
        groups[g].push(r)
    }
    // The ones who talk first among the ops too; Here and Away by name, a list one looks a name up in
    groups.ops.sort(byLatest); groups.now.sort(byLatest); groups.today.sort(byLatest)
    groups.here.sort(byName); groups.away.sort(byName)
    const heads = [["ops", "Ops"], ["now", "Talking now"], ["today", "Earlier today"], ["here", "Here"], ["away", "Away"]]
    let out = []
    for (const [k, head] of heads)
        if (groups[k].length) out = out.concat([{ head: head, count: groups[k].length }], groups[k])
    return out
}
