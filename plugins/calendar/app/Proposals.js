.pragma library

// Claude's proposals (#5132) in the calendar itself, before the user accepts them: each open change of an open proposal
// (lib/cal_offer.py) becomes what the views draw. An added event is a ghost of its own; a moved one is its old place
// marked "from" and a ghost "to" in its new one; a removed one is marked "remove". A change to every time of a
// repeating event marks each of its times on show, the moved ones shifted by as much as the named time.
// What the views get is the events with these in place: e.proposal = { offer, n, role, item } on each.

function pad(n) { return (n < 10 ? "0" : "") + n }

// "YYYY-MM-DDTHH:MM" or "YYYY-MM-DD" to a Date, and back in the same form
function parse(s) {
    const d = s.split(/[-T:]/).map(Number)
    return new Date(d[0], d[1] - 1, d[2], d[3] || 0, d[4] || 0)
}
function format(d, allDay) {
    const day = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate())
    return allDay ? day : day + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes())
}
// s moved by ms; an all-day one by whole days (a clock change mustn't move it an hour off its day)
function shift(s, ms, allDay) {
    const d = parse(s)
    if (allDay) return format(new Date(d.getFullYear(), d.getMonth(), d.getDate() + Math.round(ms / 86400000)), true)
    return format(new Date(d.getTime() + ms), false)
}

function key(calendar, uid, start) { return calendar + "|" + uid + "|" + start }

// The events of the range with the proposals in place. calendars: the window's list, for a target calendar's colour
function apply(events, offers, calendars) {
    if (!offers || !offers.length) return events
    const colour = id => { const c = (calendars || []).find(x => x.id === id); return c ? c.color : "" }
    const marks = {}, every = {}, ghosts = []
    for (const o of offers) {
        if (o.state !== "open") continue
        for (const it of o.items || []) {
            if (it.state !== "open") continue
            const p = role => ({ offer: o.id, n: it.n, role: role, item: it })
            if (it.action === "add") {
                ghosts.push({ uid: "proposal-" + o.id + "-" + it.n, calendar: it.calendar, calendar_name: it.calendar_name,
                              color: colour(it.calendar) || it.color, title: it.title, start: it.start, end: it.end,
                              all_day: it.all_day, location: it.location || "", notes: "", recurring: !!it.repeat_text,
                              proposal: p("add") })
            } else if (it.scope === "all") {
                every[it.calendar + "|" + it.uid] = { it: it, p: p }
            } else {
                marks[key(it.calendar, it.uid, it.start)] = { it: it, p: p }
            }
        }
    }
    const out = []
    for (const e of events) {
        const m = marks[key(e.calendar, e.uid, e.start)] || every[e.calendar + "|" + e.uid]
        if (!m) { out.push(e); continue }
        const it = m.it
        out.push(Object.assign({}, e, { proposal: m.p(it.action === "remove" ? "remove" : "from") }))
        if (it.action !== "move") continue
        // Its new place: the named time's move, applied to this time (every time moves by as much, and is as much
        // longer or shorter). A timed event made all-day or back takes the new times as they are
        const to = it.to, allDay = !!to.all_day
        const ms = parse(to.start).getTime() - parse(it.start).getTime()
        const longer = (parse(to.end).getTime() - parse(to.start).getTime()) - (parse(it.end).getTime() - parse(it.start).getTime())
        const same = allDay === !!e.all_day
        ghosts.push(Object.assign({}, e, { uid: "proposal-" + m.p("").offer + "-" + it.n + "-" + e.start,
                                           start: same ? shift(e.start, ms, allDay) : to.start,
                                           end: same ? shift(e.end, ms + longer, allDay) : to.end, all_day: allDay,
                                           calendar: to.calendar || e.calendar, calendar_name: to.calendar_name || e.calendar_name,
                                           color: colour(to.calendar) || e.color, proposal: m.p("to") }))
    }
    // In the views' order, as calendar events gives it: by day, all-day ones first, then by time
    return out.concat(ghosts).sort((a, b) => a.start.slice(0, 10) < b.start.slice(0, 10) ? -1 : a.start.slice(0, 10) > b.start.slice(0, 10) ? 1
                                   : (!!b.all_day - !!a.all_day) || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0))
}

// What a role says, for a tip or a list's line
function label(role) {
    return { add: "Proposed", to: "Proposed: moved here", from: "Proposed: moves away", remove: "Proposed: removed" }[role] || ""
}
