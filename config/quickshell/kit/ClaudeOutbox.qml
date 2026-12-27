import QtQuick

// What the window sent to a session and its thread doesn't show yet (#3926): a message shows at once, faint, before
// `tasks say` has even returned, and stays so until the thread read back has it, as the session's own pending line
// (lib/pending.py: queued, sent, failed) or in its conversation. One that didn't go stays red with Retry. An answer on
// the question card too (#3896): Claude Code writes it to the conversation only once it has read it.
// Kept by key (a task's id, a project's for its PM, a story's), so a page left and opened again still has them. The
// kit's, for every ClaudeThread: Tasks' task page and PM pane, Story's Claude.
QtObject {
    id: box
    property var items: ({})          // key → [{ id, text, matches, base, state, at, chosen?, error? }]
    property var hidden: ({})         // key → [at]: the session's failed lines put away with Discard
    // key → [{ old, text }]: a queued message changed in its place (↑ in the field, #4052), shown changed at once,
    // until the thread read back has the queue without old ("" for text: taken away)
    property var edited: ({})
    property int serial: 0
    readonly property int hiddenMax: 50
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
    // What the thread has now: id → the place among the matching lines its line has. Each of n lines with the same
    // words is one item's, oldest first: two quick sends of "yes" both have base 0, and the first read back isn't the
    // second's too (#4773), which could still fail and then would have no line to say so. A failed one has none, but a
    // lost one (restore) may
    function arrivedIds(key, lines) {
        const ids = {}, next = {}, counts = {}
        for (const it of items[key] || []) {
            if (it.state === "failed" && !it.lost) continue
            const k = JSON.stringify(it.matches)
            if (!(k in counts)) { counts[k] = count(lines, it.matches); next[k] = 0 }
            const at = Math.max(it.base, next[k])
            next[k] = at + 1
            if (at < counts[k]) ids[it.id] = at
        }
        return ids
    }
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
    // request: the ask's id, kept for Retry (again), which answers that one or none (#4705)
    function answer(key, lines, ask, chosen, request) {
        const qs = ((ask || {}).input || {}).questions || []
        const text = chosen.length === 1 ? String(chosen[0]) : chosen.map((a, i) => {
            const q = String((qs[i] || {}).question || "")
            return (q.length > 80 ? q.slice(0, 79) + "…" : q) + " → " + a
        }).join("\n")
        return add(key, text, lines, { chosen: chosen, request: request || "" })
    }
    // state: sent, queued, or failed with error (the command's words)
    function set(key, id, state, error) {
        // Failed, though the thread read last has its line and no other with the same words waits: the say broke after
        // the session had it (a cut ssh), so it went (#4773 review)
        if (state === "failed") {
            const it = (items[key] || []).find(x => x.id === id)
            const k = it ? JSON.stringify(it.matches) : ""
            if (it && (id in arrivedIds(key, lastLines[key] || []))
                    && !(items[key] || []).some(x => x.id !== id && x.state !== "failed" && JSON.stringify(x.matches) === k)) {
                drop(key, id)
                return
            }
        }
        put(key, (items[key] || []).map(it => it.id === id ? Object.assign({}, it, { state: state, error: error || "" }) : it))
    }
    function drop(key, id) { put(key, (items[key] || []).filter(it => it.id !== id)) }
    // A thread read: what it has now leaves the outbox for good (a queued line later joined with others into one
    // turn's prompt doesn't match any more), and so does what waited too long
    property var lastLines: ({})      // key → the thread read last (not bound to: set() looks at it)
    function seen(key, lines) {
        lastLines[key] = lines
        const now = Date.now(), before = items[key] || [], came = arrivedIds(key, lines)
        // One still sending stays whatever the thread has: its say hasn't answered, and may yet fail (#4773)
        const kept = before.filter(it => (it.state === "sending" && now - it.at < keepMs)
                                         || (!(it.id in came) && (it.state === "failed" || now - it.at < keepMs)))
        if (kept.length !== before.length) {
            // The lines of those gone are counted still: the ones after them wait for a line past theirs
            const past = {}, after = []
            for (const it of before) {
                const k = JSON.stringify(it.matches)
                if (kept.indexOf(it) < 0) { if (it.id in came) past[k] = came[it.id] + 1 }
                else after.push(k in past && it.base < past[k] ? Object.assign({}, it, { base: past[k] }) : it)
            }
            put(key, after)
        }
        // A change stays while its old words still wait in the queue, or are a change before it, not yet read back
        const changes = edited[key] || [], still = []
        for (const e of changes)
            if (queuedText(lines).indexOf(e.old) >= 0 || still.some(x => x.text === e.old)) still.push(e)
        if (still.length !== changes.length) setEdited(key, still)
    }
    function queuedText(lines) {
        return (lines || []).filter(l => l.role === "user" && l.kind === "text" && l.pending === "queued" && !l.from)
                            .map(wordsOf)
    }
    // A line's own words: a long one waiting or failed shows cut and has them all as whole (pending.py, #6111)
    function wordsOf(l) { return l.whole || l.text }
    function setEdited(key, list) { const o = Object.assign({}, edited); o[key] = list; edited = o }
    // A queued message changed (TaskTalk.edit, PmPane.edit): its line shows the new words before the queue is read
    // back. One of the window's own not yet read back is changed itself, to be found by its new words
    function edit(key, old, text, lines) {
        setEdited(key, (edited[key] || []).concat([{ old: old, text: text }]))
        const mine = (items[key] || []).filter(it => it.state === "queued" && it.text === old).pop()
        if (!mine) return
        if (!text) { drop(key, mine.id); return }
        const matches = [text.slice(0, 200)]
        put(key, (items[key] || []).map(it => it === mine
            ? Object.assign({}, it, { text: text, matches: matches, base: count(lines, matches) }) : it))
    }
    // The change didn't go (the session had taken it, or an error): the line as the thread has it again
    function unedit(key, old, text) {
        setEdited(key, (edited[key] || []).filter(e => !(e.old === old && e.text === text)))
    }
    // What failed, for the ClaudeThread showing key (its outbox): the field had been emptied of an edit's new words,
    // and a question card's Allow or Deny waits with a spinner until a new ask (#4773)
    signal editFailed(string key, string old, string text)
    signal answerFailed(string key)
    function editLost(key, old, text) { unedit(key, old, text); editFailed(key, old, text) }
    function answerLost(key) { answerFailed(key) }
    // What isn't known to have gone, by key, for the disk (AppDraft, #5048), and the last window's put back: one that
    // was on its way as the window went may have gone or not. It shows as not sent, until its thread is read and has it
    readonly property var unsent: {
        const o = {}
        for (const key in items) {
            const list = items[key].filter(it => it.state === "sending" || it.state === "failed")
            if (list.length) o[key] = list
        }
        return Object.keys(o).length ? o : null
    }
    function restore(saved) {
        for (const key in saved || {}) {
            const back = saved[key].map(it => Object.assign({}, it, { id: ++serial }, it.state !== "sending" ? {}
                : { state: "failed", lost: true, error: "The window closed before it was known whether this went." }))
            put(key, back.concat(items[key] || []))
            if (lastLines[key]) seen(key, lastLines[key])
        }
    }
    // The thread as it shows: the session's lines (without failed ones put away) and then what is still on its way
    function merged(key, lines) {
        const away = hidden[key] || []
        const out = (lines || []).filter(l => !(l.pending === "failed" && away.indexOf(l.at) >= 0))
        const came = arrivedIds(key, lines)
        for (const it of items[key] || [])
            if (!(it.id in came))
                out.push({ role: "user", kind: "text", text: it.text, local: it.id, error: it.error || "",
                           pending: it.state === "sending" ? "sent" : it.state })
        // The changes, in their order (a change of a change finds its line by the words the first gave it)
        for (const e of edited[key] || []) {
            let i = out.length - 1
            while (i >= 0 && !(out[i].pending === "queued" && out[i].role === "user" && !out[i].from && wordsOf(out[i]) === e.old)) i--
            if (i < 0) continue
            if (e.text) out[i] = Object.assign({}, out[i], { text: e.text, whole: "" })
            else out.splice(i, 1)
        }
        return out
    }

    // Retry: { text, chosen, said, request } to send again (chosen: a card's answers; said: words in their place;
    // request: the ask they answer), the failed line taken away
    function again(key, line) {
        if (!line.local) return { text: wordsOf(line) }
        const it = (items[key] || []).find(x => x.id === line.local) || { text: line.text }
        drop(key, line.local)
        return { text: it.text, chosen: it.chosen, said: !!it.said, request: it.request || "" }
    }
    function discard(key, line) {
        if (line.local) { drop(key, line.local); return }
        // the newest hiddenMax a thread's: an old failed line has left the session's lines long before (#4775)
        const o = Object.assign({}, hidden); o[key] = (o[key] || []).concat([line.at]).slice(-hiddenMax); hidden = o
    }
}
