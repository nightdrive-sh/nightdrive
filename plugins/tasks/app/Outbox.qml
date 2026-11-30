import QtQuick

// What the window sent to a session and its thread doesn't show yet (#3926): a message shows at once, faint, before
// `tasks say` has even returned, and stays so until the thread read back has it, as the session's own pending line
// (lib/pending.py: queued, sent, failed) or in its conversation. One that didn't go stays red with Retry. An answer on
// the question card too (#3896): Claude Code writes it to the conversation only once it has read it.
// Kept by key (a task's id, a project's for its PM), so a page left and opened again still has them.
QtObject {
    id: box
    property var items: ({})          // key → [{ id, text, matches, base, state, at, chosen?, error? }]
    property var hidden: ({})         // key → [at]: the session's failed lines put away with Discard
    property int serial: 0
    readonly property int keepMs: 10 * 60 * 1000   // a message typed into a terminal that never shows: not for ever

    // How many of your lines in the thread have every one of matches in them: the session's line for a message is
    // the message (several queued ones joined, another session's with a line before it), an answer's the answers.
    // Not a failed one: a Retry of it is a new line, which would otherwise never count as come
    function count(lines, matches) {
        let n = 0
        for (const l of lines || [])
            if (l.role === "user" && l.kind === "text" && l.pending !== "failed" && matches.every(m => (l.text || "").indexOf(m) >= 0)) n++
        return n
    }
    function put(key, list) { const o = Object.assign({}, items); o[key] = list; items = o }
    function arrived(it, lines) { return it.state !== "failed" && count(lines, it.matches) > it.base }

    // A message (or a card's answers: extra.chosen, and the text that shows them) on its way; returns its id
    function add(key, text, lines, extra) {
        const matches = extra && extra.chosen ? extra.chosen.map(a => String(a).slice(0, 200)) : [text.slice(0, 200)]
        const it = Object.assign({ id: ++serial, text: text, matches: matches, base: count(lines, matches),
                                   state: "sending", at: Date.now() }, extra || {})
        put(key, (items[key] || []).concat([it]))
        return it.id
    }
    // A question's answers (ask: the AskUserQuestion waiting), shown as the conversation will (transcript.py
    // _answered): one answer as it is, several each after its question
    function answer(key, lines, ask, chosen) {
        const qs = ((ask || {}).input || {}).questions || []
        const text = chosen.length === 1 ? String(chosen[0]) : chosen.map((a, i) => {
            const q = String((qs[i] || {}).question || "")
            return (q.length > 80 ? q.slice(0, 79) + "…" : q) + " → " + a
        }).join("\n")
        return add(key, text, lines, { chosen: chosen })
    }
    // state: sent, queued, or failed with error (the command's words)
    function set(key, id, state, error) {
        put(key, (items[key] || []).map(it => it.id === id ? Object.assign({}, it, { state: state, error: error || "" }) : it))
    }
    function drop(key, id) { put(key, (items[key] || []).filter(it => it.id !== id)) }
    // A thread read: what it has now leaves the outbox for good (a queued line later joined with others into one
    // turn's prompt doesn't match any more), and so does what waited too long
    function seen(key, lines) {
        const now = Date.now(), before = items[key] || []
        const kept = before.filter(it => !arrived(it, lines) && (it.state === "failed" || now - it.at < keepMs))
        if (kept.length !== before.length) put(key, kept)
    }
    // The thread as it shows: the session's lines (without failed ones put away) and then what is still on its way
    function merged(key, lines) {
        const away = hidden[key] || []
        const out = (lines || []).filter(l => !(l.pending === "failed" && away.indexOf(l.at) >= 0))
        for (const it of items[key] || [])
            if (!arrived(it, lines))
                out.push({ role: "user", kind: "text", text: it.text, local: it.id, error: it.error || "",
                           pending: it.state === "sending" ? "sent" : it.state })
        return out
    }

    // Retry: { text, chosen } to send again (chosen: a card's answers), the failed line taken away
    function again(key, line) {
        if (!line.local) return { text: line.text }
        const it = (items[key] || []).find(x => x.id === line.local) || { text: line.text }
        drop(key, line.local)
        return { text: it.text, chosen: it.chosen }
    }
    function discard(key, line) {
        if (line.local) { drop(key, line.local); return }
        const o = Object.assign({}, hidden); o[key] = (o[key] || []).concat([line.at]); hidden = o
    }
}
