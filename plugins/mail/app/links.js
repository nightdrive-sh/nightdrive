.pragma library

// A plain-text message as rich text for the read view: web links clickable, quoted lines quiet (#2224).
// A bare URL stops where the sentence goes on: "(see https://a.b/c)." links https://a.b/c, not "c).", while a
// Wikipedia address's own parentheses (…/Heat_(1995_film)) stay in it. A Markdown link [text](url), as Claude and
// GitHub's mails write them, shows its text as the link. An address alone in square brackets, as newsletters' text made
// from HTML writes a link ("Docs: Variants → [https://…]"), shows as the link without its brackets (#3321).
// Outlook writes a link as "words<https://…>" and a picture as its address in brackets, so a shared file reads
// "[https://…/xlsx.png]Report.xlsx<https://…sharepoint…>": the picture goes, and the words show as the link (#3626).
// Tested by links_test.py (runs this file in Quickshell).

// One pattern for all, in one literal (Qt's engine doubles the escapes of a RegExp's .source, so they can't be
// joined from parts): a Markdown link, its text in 1 and its URL in 2, which may hold balanced parentheses one level
// deep; a picture's address alone in brackets, in 3; Outlook's <URL>, in 4 (its words before it are found by line(),
// looking back: a pattern for them went back over the whole line from every character, seconds for a long one, and
// Qt's engine gave up after ~1000 characters, so the rest of the line went unlinked, #4712); an address alone in
// brackets, in 5 (after the Markdown link, so [https://a](https://b) stays one); or a bare URL, up to a space or a
// character that can't be in one unescaped.
const LINK = /\[([^\[\]\n]+)\]\((https?:\/\/[^\s()<>"]*(?:\([^\s()<>"]*\)[^\s()<>"]*)*)\)|\[(https?:\/\/[^\s\[\]<>"]+\.(?:png|jpe?g|gif|svg|webp)(?:\?[^\s\[\]<>"]*)?)\]|<(https?:\/\/[^\s<>"]+)>|\[(https?:\/\/[^\s\[\]<>"]+)\]|https?:\/\/[^\s<>"]+/gi

// The words of "words<URL>" that are the link: those after the sentence or clause before them ("Hi, the file is
// here<…>" links "the file is here"), as Outlook gives no mark where the link's own words begin.
const LEAD = /^(.*(?:[.!?:;,]\s|\s-\s|\s–\s))/
// What Outlook's words can't hold: they start after the last of these (or after an address, as http:// shows)
const NOT_WORDS = /[<>|\[\]\n\u200b]|https?:\/\//gi

function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
}

function count(s, ch) { return s.split(ch).length - 1 }

// The URL without what follows it in the sentence: a full stop, comma and the like at the end, and a closing
// parenthesis or bracket that has no opening one in the URL (the URL was written in them: "[see https://a.b]").
// Repeated, as ")." and ".)" both end sentences. The counts are kept as it goes, so a URL ending in a thousand ")"
// costs no more than its length.
function trim(url) {
    let end = url.length, close = count(url, ")"), open = count(url, "("), shut = count(url, "]"), opened = count(url, "[")
    for (;;) {
        const ch = url[end - 1]
        if (/[.,;:!?'*]/.test(ch)) end--
        else if (ch === ")" && close > open) { end--; close-- }
        else if (ch === "]" && shut > opened) { end--; shut-- }
        else return url.slice(0, end)
    }
}

// A link's words that are an address themselves (www.bank.fi, bank.fi, https://bank.fi/x), as its host in lower case
// without www.; "" for words that aren't one. Any letters count (a lookalike's Cyrillic а too); a file's name
// (Report.xlsx) is no address.
const FILES = /\.(pdf|docx?|xlsx?|pptx?|od[tsp]|rtf|txt|csv|png|jpe?g|gif|zip|ics|html?|md|mp[34]|mov)$/i
function shownHost(words) {
    const m = /^(https?:\/\/)?((?:[^\s.\/:?#@<>"'()\[\]]+\.)+[^\s\d.\/:?#@<>"'()\[\]_-]{2,})([\/:?#]\S*)?$/i.exec(words)
    if (!m || !m[1] && !m[3] && FILES.test(m[2]) && !/^www\./i.test(m[2])) return ""
    return m[2].toLowerCase().replace(/^www\./, "")
}
// Where a link goes: its host, after any user:password@ (https://bank.fi:pw@evil.example goes to evil.example)
function host(url) {
    const m = /^https?:\/\/(?:[^\/?#]*@)?([^\/?#:@]*)/i.exec(url)
    return m ? m[1].toLowerCase().replace(/^www\./, "") : ""
}

// A link: its words, as the sender wrote them. Words with an address of another site than where the link goes in
// them (www.bank.fi<https://evil…>, [https://bank.fi](https://evil…), "Log in at bank.fi<https://evil…>") are shown
// as they are, and the real address beside them as the link, so it is seen before it is followed (#4712).
function anchor(href, text, accent) {
    const a = '<a href="' + esc(href) + '" style="color:' + accent + '">'
    if (text !== href && misleads(text, href)) return esc(text) + " (" + a + esc(href) + "</a>)"
    return a + esc(text) + "</a>"
}
function misleads(text, href) {
    const to = host(href)
    // Zero-width characters split nothing a reader sees: "www.bank.fi\u200b" is still the address
    for (const word of text.replace(/[\u200b-\u200d\u2060\ufeff]/g, "").split(/\s+/)) {
        // Without the punctuation around it ("(bank.fi).")
        let a = 0, b = word.length
        while (a < b && "([<\"'“”„«»‘’‚‹›".indexOf(word[a]) >= 0) a++
        while (b > a && ")]>\"'“”«»‘’‹›.,;:!?".indexOf(word[b - 1]) >= 0) b--
        const shown = shownHost(word.slice(a, b))
        if (shown && shown !== to) return true
    }
    return false
}

// One line of text with its links as <a>, the rest escaped
function line(l, accent) {
    let out = "", at = 0, m
    LINK.lastIndex = 0
    while ((m = LINK.exec(l)) !== null) {
        const before = l.slice(at, m.index)
        if (m[2] !== undefined) {
            out += esc(before) + anchor(m[2], m[1], accent)
            at = m.index + m[0].length
        } else if (m[3] !== undefined) {
            // A picture Outlook left as its address (a file type's icon, a logo): nothing to read or open
            out += esc(before)
            at = m.index + m[0].length
        } else if (m[4] !== undefined) {
            // "Report.xlsx<https://…>": the words are the link, without the sentence before them. Outlook writes no
            // space before "<": with one ("See <https://…>"), or no words, the address is the link, without its brackets.
            let from = 0, b
            NOT_WORDS.lastIndex = 0
            while ((b = NOT_WORDS.exec(before)) !== null) from = b.index + 1
            const words4 = before.slice(from)
            const lead = /\s$/.test(words4) ? words4 : (words4.match(LEAD) || ["", ""])[1]
            const rest = words4.slice(lead.length)
            const words = rest.trim()
            out += esc(before.slice(0, from) + lead + rest.match(/^\s*/)[0])     // not trimStart(): Qt's engine has none
            out += anchor(m[4], words || m[4], accent)
            at = m.index + m[0].length
        } else if (m[5] !== undefined) {
            // [https://…]: the brackets only marked the address, so they go. Its own trailing "." stays in it: the
            // brackets already say where it ends.
            out += esc(before) + anchor(m[5], m[5], accent)
            at = m.index + m[0].length
        } else {
            const url = trim(m[0])
            out += esc(before)
            // "https://." alone is no address: leave it as text
            if (url.length > url.indexOf("//") + 2) out += anchor(url, url, accent)
            else out += esc(url)
            at = m.index + url.length
            LINK.lastIndex = at
        }
    }
    return out + esc(l.slice(at))
}

// The whole body: lines joined with <br>, a quoted line (> …) in the faint colour
function rich(t, accent, faint) {
    return t.replace(/\r/g, "").split("\n").map(l => {
        const h = line(l, accent)
        return /^\s*>/.test(l) ? '<span style="color:' + faint + '">' + h + '</span>' : h
    }).join("<br>")
}
