.pragma library

// Your notes in the search (#5670): what is typed is notmuch's query, which knows nothing of the notes, so each plain
// word (or "phrase") that a note has becomes (word or id:"…"), the noted messages by their ids. So a note's word finds
// its thread, also beside the mail's own words and terms (matti paid, from:matti paid), and the query's and, or, not
// and parentheses mean what they did. A word is found from its start, as the search shows results while it is typed.

const MOST = 300        // ids a word may bring: "a" starts a word in most notes, and a command has a length

// A text's words, in lower case, with a space around each: " paid 22 12 "
function words(s) {
    const w = String(s).normalize("NFC").toLowerCase().split(/[\s!-\/:-@\[-`{-~«»“”„‘’…–—·•¿¡]+/).filter(x => x)
    return w.length ? " " + w.join(" ") + " " : ""
}

// The messages whose notes have w: whole words for a phrase, else its last word from its start on
function having(w, notes, whole) {
    const find = words(w)
    if (!find) return []
    const part = whole ? find : find.slice(0, -1), ids = []
    for (let i = notes.length - 1; i >= 0 && ids.length < MOST; i--)
        if (words(notes[i].text).indexOf(part) >= 0 && ids.indexOf(notes[i].message) < 0) ids.push(notes[i].message)
    return ids
}

// A field's value from i on, as it is: "…", {…}, /…/, (…) or up to a space or parenthesis. Returns where it ends
function valueEnd(t, i) {
    const pair = { '"': '"', "{": "}", "/": "/" }[t[i]]
    if (pair) {
        const end = t.indexOf(pair, i + 1)
        return end < 0 ? t.length : end + 1
    }
    if (t[i] === "(") {
        let depth = 0
        for (let j = i; j < t.length; j++) {
            if (t[j] === "(") depth++
            else if (t[j] === ")" && --depth === 0) return j + 1
        }
        return t.length
    }
    while (i < t.length && !/[\s()]/.test(t[i])) i++
    return i
}

// text: the search as typed; notes: [{ message, text }]; idQuery: a message's id as a quoted term (Notmuch.qml)
function query(text, notes, idQuery) {
    // near and adj take only words beside them
    if (!notes.length || /(^|[\s()])(near|adj)(\/\d+)?($|[\s()])/i.test(text)) return text
    let out = "", i = 0
    const add = (term, ids) => { out += ids.length ? "(" + term + " or " + ids.map(idQuery).join(" or ") + ")" : term }
    while (i < text.length) {
        const ch = text[i]
        if (/[\s()]/.test(ch)) { out += ch; i++; continue }
        if (ch === '"') {
            const end = text.indexOf('"', i + 1)
            if (end < 0) return out + text.slice(i)     // still being typed
            const phrase = text.slice(i, end + 1)
            add(phrase, having(phrase, notes, true))
            i = end + 1
            continue
        }
        const field = /^[+-]?[A-Za-z_]+:/.exec(text.slice(i, i + 40))
        if (field) {
            const end = valueEnd(text, i + field[0].length)
            out += text.slice(i, end)
            i = end
            continue
        }
        let j = i
        while (j < text.length && !/[\s()"]/.test(text[j])) j++
        const word = text.slice(i, j)
        if (/^(and|or|not|xor)$/i.test(word) || /^[+-]/.test(word)) out += word
        else add(word, having(word, notes, false))
        i = j
    }
    return out
}

// The places the keys step through in a thread (ThreadPick.qml): each message, then its notes
function stops(messages, notesOf) {
    const out = []
    for (const m of messages) {
        out.push({ message: m.id, note: "" })
        for (const n of notesOf(m.id)) out.push({ message: m.id, note: n.id })
    }
    return out
}
