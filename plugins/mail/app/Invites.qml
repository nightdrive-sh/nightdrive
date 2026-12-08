import QtQuick

// The invitation cards' state, by message id (#4714), and the commands behind them: `nightmail invitation` (lib/invitation.py).
// Not in the card (Invitation.qml): a thread read again makes its cards anew, and the answer sent from one itself
// brings a read. The card then forgot the answer and looked unanswered, and the toast stayed at "Sending your answer…",
// as the one waiting for the command had gone. Here both stay, also over another thread opened meanwhile, and a message
// window's card shows the same as the main window's.
QtObject {
    id: invites
    required property var win
    readonly property var nm: win.mailer

    // { id: { info, failed, busy, notice, sending, given } }:
    // info: `calendar invite --json` (title, start, end, state, existing, calendars …), null for no card
    // notice: what the last press ended with when it wasn't plain success ({ text, danger }): its error, or a note (the
    //   mail went, the calendar didn't take it). It stays until the next press, as the toast goes before it can be read (#3310)
    // sending, given: the answer on its way, and the one sent from here (InviteAnswer.qml)
    property var cards: ({})
    readonly property var blank: ({ info: null, failed: "", busy: false, notice: null, sending: "", given: "" })
    function of(id) { return cards[id] || blank }
    function set(id, change) {
        const all = Object.assign({}, cards)
        all[id] = Object.assign({}, of(id), change)
        cards = all
    }
    function parse(t) { try { return JSON.parse(t) } catch (e) { return { error: "No answer from Calendar" } } }
    function answerIn(info) { return info && info.reply && info.reply.answer ? info.reply.answer : "" }

    // Read as each card is made, so what Calendar has changed since shows; what is known shows until it comes
    property var reads: ({})            // the newest read of each: one that began before an answer went doesn't undo it
    function load(id) {
        const mine = reads[id] = (reads[id] || 0) + 1
        nm.nightmail(["invitation", id], t => {
            if (reads[id] !== mine) return
            const r = parse(t), was = of(id)
            // No Calendar, or no invitation after all: no card. Another failure shows in it.
            if (r.calendar === false || r.invitation === false) { set(id, { info: null }); return }
            if (r.error) { set(id, { failed: r.error, info: was.info || { state: "error", title: "Invitation", calendars: [] } }); return }
            // The calendar's answer, once it changes, is newer than the one sent from here
            const newer = was.info && answerIn(r) !== answerIn(was.info)
            set(id, { failed: "", info: r, given: newer ? "" : was.given })
            const ids = r.calendars.map(x => x.id)
            if (ids.indexOf(win.inviteCalendar) < 0) win.inviteCalendar = ids.length ? ids[0] : ""
        })
    }

    // answer: { key, partstat } when it is one to the organiser, kept once it has gone
    function act(id, args, doing, answer) {
        if (of(id).busy) return
        set(id, { busy: true, notice: null, sending: answer ? answer.key : "" })
        win.say(doing, { sticky: true })
        nm.nightmail(["invitation", id].concat(args), t => {
            const r = parse(t)
            // A failure, or a success with a note, is a danger toast, which stays longer; the card keeps its words
            win.say(r.error || r.said + (r.note ? ". " + r.note : ""), { danger: !!(r.error || r.note) })
            set(id, { busy: false, sending: "", notice: r.error || r.note ? { text: r.error || r.note, danger: !!r.error } : null,
                      given: answer && !r.error ? answer.partstat : of(id).given })
            load(id)
        })
    }
}
