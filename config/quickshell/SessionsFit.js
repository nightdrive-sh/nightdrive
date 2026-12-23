.pragma library
// How the bottom bar's chips share its width (SessionsBar.qml's layout measures the names, this fits them in; #5836).
// While everything fits, each chip is as wide as its own text. When it doesn't, room is found in this order, each step
// only when the one before wasn't enough:
//   1. the chips that aren't leads share what is left equally: their times go, then names shorten
//   2. too narrow for names, the dots between groups draw in, which may bring the names back
//   3. every chip that isn't a lead is its icon alone, and the leads' names shorten, then go
//   4. the last sessions go behind a "+N" chip; one that asks you something is the last to go there, before it the
//      one you're in and the ones that want you (keep)
// Without the last one the row went on under Ask Claude and past the screen's edge.

// items: SessionGroups.row's ({ kind: "chip", lead } or { kind: "dot" }); own: each chip's width for its whole text (a
// dot's is not read); room: the px for the items and the +N, with a gap after each; keep(i): how much chip i should stay
// (0 = goes first), asked only when some must go; m: SessionsBar's measures { gap, dot, dotTight, minChip, textMin, timeW, more }.
// Returns each item's { widths, times: whether its time shows, icons: the icon alone, hidden }, and more: how many
// sessions are hidden.
function fit(items, own, room, keep, m) {
    const isDot = i => items[i].kind === "dot"
    const all = items.map((it, i) => i)
    const chips = all.filter(i => !isDot(i))
    const leads = chips.filter(i => items[i].lead), others = chips.filter(i => !items[i].lead)
    const sum = (list, w) => list.reduce((a, i) => a + w(i), 0)
    const widths = own.slice(), times = all.map(() => false), hidden = all.map(() => false)
    const dots = w => { for (const i of all) if (isDot(i)) widths[i] = w }
    // What the dots, the gaps and the leads leave for the others
    const left = () => room - m.gap * items.length - sum(all.filter(i => isDot(i) || items[i].lead), i => widths[i])
    const done = more => ({ widths: widths, times: times, hidden: hidden, more: more,
        // The icon alone only on a chip squeezed below textMin: one whose whole name is shorter than that ("Tori") is
        // as wide as its own, and textMin alone left it nameless, just its spinner (#3734)
        icons: all.map(i => !isDot(i) && widths[i] < m.textMin && widths[i] < own[i]) })

    const share = () => others.length ? Math.floor(left() / others.length) : 0
    for (const w of [m.dot, m.dotTight]) {
        dots(w)
        if (sum(others, i => own[i]) <= left()) {
            for (const i of others) times[i] = true
            return done(0)
        }
        if (share() >= m.textMin) break   // names still show: the dots keep their room
    }
    if (others.length && share() >= m.minChip) {
        const s = share()
        // A tag isn't counted: the chip drops it on its own before shortening the name (SessionChip.tagShown)
        for (const i of others) { widths[i] = s; times[i] = s >= m.textMin + m.timeW }
        return done(0)
    }
    for (const i of others) widths[i] = m.minChip
    const over = left() - m.minChip * others.length + sum(leads, i => own[i])   // what the leads have between them
    const each = leads.length ? Math.floor(over / leads.length) : 0
    for (const i of leads) widths[i] = each >= m.textMin ? Math.min(own[i], each) : m.minChip
    if (sum(all, i => widths[i] + m.gap) <= room) return done(0)

    // The least wanted go first, from the row's end; a dot shows only between two chips still there
    const order = chips.map(i => ({ i: i, keep: keep(i) })).sort((a, b) => a.keep - b.keep || b.i - a.i)
    let more = 0
    const hideDots = () => {
        let dot = -1, any = false
        for (const i of all) {
            if (isDot(i)) { hidden[i] = true; if (any) dot = i }
            else if (!hidden[i]) { if (dot >= 0) hidden[dot] = false; dot = -1; any = true }
        }
    }
    for (const o of order) {
        hidden[o.i] = true
        more++
        hideDots()
        if (sum(all, i => hidden[i] ? 0 : widths[i] + m.gap) + m.more + m.gap <= room) break
    }
    return done(more)
}
