import QtQuick
import qs.kit
import "Dates.js" as Dates

// One proposal of Claude's (#5132), the kit's ClaudeOfferCard: each change on a row, what it does and when, as
// lib/chat_offer.py read it from the calendar (not as Claude tells it), with what it means beyond this calendar in the
// warning colour: the invited people hear of it, others see a shared calendar, a repeating event's change is this time or
// every time. A click on a row shows its day.
ClaudeOfferCard {
    id: root
    required property var win
    // items: [{ n, action, state, title, start, end, all_day, calendar_name, to, scope, repeat_text, invited, shared }]
    note: "Faint in the calendar until you accept. Nothing is written before that."
    onOpened: i => win.showProposalDay((i.action === "move" ? i.to.start : i.start).slice(0, 10))
    look: i => ({
        glyph: { add: "calendar-plus", move: "move-right", remove: "calendar-x" }[i.action], danger: i.action === "remove",
        title: { add: "Add", move: "Move", remove: "Remove" }[i.action] + " " + i.title,
        lines: [{ text: line(i) }]
            // What an added event carries besides: written as it is when accepted, so seen first
            .concat((i.action === "add" ? [i.location, i.notes].filter(t => t) : []).map(t => ({ text: t, color: c.text, most: 6 })))
            .concat(notes(i).map(t => ({ text: t, color: c.warning })))
    })

    // "Tue 15 Dec 13:00 – 15:00", "Fri 18 Dec, all day"
    function when(start, end, allDay) { return Dates.brief(start, end, allDay, Regional) }
    function line(i) {
        if (i.action === "move") {
            const to = i.to
            return when(i.start, i.end, i.all_day) + "  →  " + when(to.start, to.end, to.all_day)
                + (to.calendar !== i.calendar ? ", to " + to.calendar_name : "")
        }
        return when(i.start, i.end, i.all_day) + " · " + i.calendar_name
    }
    function notes(i) {
        const out = []
        if (i.repeat_text) out.push(i.scope === "all" ? "Every time (" + i.repeat_text.toLowerCase() + ")" : "Only this time of a repeating event")
        if (i.invited && i.action !== "add") out.push(i.invited + (i.invited === 1 ? " invited person hears" : " invited people hear") + " of it")
        if (i.shared) out.push("Shared: others see " + (i.action === "move" && i.to.calendar !== i.calendar ? i.calendar_name + " and " + i.to.calendar_name : i.calendar_name))
        return out
    }
}
