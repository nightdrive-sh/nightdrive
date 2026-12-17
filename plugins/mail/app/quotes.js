.pragma library

// Where a reply's quoted history starts, so the read view shows the message's own text and folds the rest behind one
// row (#5359). A work mail answered in Outlook carries every earlier message of the thread under its few lines.
// Found: Outlook/Exchange's header block (From, Sent or Date, To or Subject, often after a line of underscores or
// "-----Original Message-----"), Gmail's and Apple's "On … wrote:" over ">" lines, and a run of ">" lines the
// message ends with; in HTML, the marks those programs put where the quote starts (gmail_quote, divRplyFwdMsg,
// Outlook's border-top line, <blockquote type="cite"> …). Nothing is hidden when the finding isn't sure: no own text
// above it, own text after a quote (an answer written between the quoted lines), or a forward, whose content is the
// message itself (its header stays in sight). Pure functions, tested by quotes_test.py under Node.

// Header names in the languages Outlook writes them in, each to what it is
const HEADS = {
    from: ["from", "lähettäjä", "från", "von", "de", "fra", "van", "od", "da"],
    // Outlook's own word for it: a form or a booking has a Date, hardly ever a Sent
    sent: ["sent", "lähetetty", "skickat", "gesendet", "envoyé", "enviado", "verzonden", "sendt", "inviato", "wysłano"],
    date: ["date", "päivämäärä", "datum", "data", "päiväys"],
    to: ["to", "vastaanottaja", "till", "an", "à", "para", "aan", "til", "a", "do"],
    cc: ["cc", "kopio", "kopia", "kopie"],
    subject: ["subject", "aihe", "ämne", "betreff", "objet", "asunto", "onderwerp", "emne", "oggetto", "temat"]
}
const KIND = (() => {
    const k = Object.create(null)
    for (const name in HEADS) for (const w of HEADS[name]) k[w] = name
    return k
})()
// "From: …", Outlook's "*From:* …" as its HTML reads in plain text
const HEAD = /^\s*\*?([^\s:*][^:*]{0,24}?)\*?\s*:\*?\s*(.*)$/
// A forward's subject: Fwd, FW, and Outlook's translations (Finnish VL, Swedish VB, German WG, French TR, Spanish
// RV); Finnish VS and Swedish SV are a reply's
const FORWARD_SUBJECT = /^\s*(fwd?|vl|vb|wg|tr|rv)\s*:/i
// A forward's own separator line: Gmail's, Thunderbird's, Apple's "Begin forwarded message:", their translations
const FORWARD_LINE = /^\s*(-{2,}\s*)?(forwarded message|original message follows|välitetty viesti|edelleenlähetetty viesti|vidarebefordrat meddelande|weitergeleitete nachricht|message transféré|mensaje reenviado)\b|^\s*(begin forwarded message|alku välitetylle viestille)\s*:/i
// Outlook's line over its header block
const SEPARATOR = /^\s*(_{8,}|-{3,}\s*(original message|alkuperäinen viesti|ursprüngliche nachricht|message d'origine|originalmeddelande|opprinnelig melding|mensaje original|oorspronkelijk bericht)\s*-{3,})\s*$/i
// The end of "On … wrote:": the words Gmail, Apple Mail and Thunderbird write it with
const WROTE = /(wrote|kirjoitti|skrev|schrieb|a écrit|escribió|scrive|schreef|napisał)\s*:?\s*$/i
const QUOTED = /^\s*>/
// A short run of ">" lines (a line answered) costs no room: folding it would only hide
const MIN_QUOTED = 3

function blank(l) { return l.trim() === "" }

// The header line's kind (from, date …) and value, or null
function head(line) {
    const m = HEAD.exec(line)
    if (!m) return null
    const kind = KIND[m[1].trim().toLowerCase()]
    return kind ? { kind: kind, value: m[2] } : null
}

// The header block starting at line i, when it is one a mail program writes (From first, then a date, and To or
// Subject, in the lines up to a blank one): { subject, sure }, sure when it is Outlook's very own (Sent, To and
// Subject), which needs no separator line over it to be told from a contact form's or a booking's lines. Else null.
function block(lines, i) {
    const first = head(lines[i] || "")
    if (!first || first.kind !== "from") return null
    const seen = { from: true }
    let subject = ""
    for (let j = i + 1; j < lines.length && j < i + 12 && !blank(lines[j]); j++) {
        const h = head(lines[j])
        if (!h) continue
        seen[h.kind] = true
        if (h.kind === "subject") subject = h.value
    }
    return (seen.sent || seen.date) && (seen.to || seen.subject)
        ? { subject: subject, sure: !!(seen.sent && seen.to && seen.subject) } : null
}

// The first Outlook header block in the lines outside ">" quotes: { start (its separator line, if any), subject }.
// marked: the HTML's mark has already said where the block is, which stands for the separator line.
function outlook(lines, marked) {
    for (let i = 0; i < lines.length; i++) {
        if (QUOTED.test(lines[i])) continue
        const b = block(lines, i)
        if (!b) continue
        // Its separator line, just above or with one blank line between
        let start = i
        for (let j = i - 1; j >= 0 && j >= i - 2; j--) {
            if (SEPARATOR.test(lines[j])) { start = j; break }
            if (!blank(lines[j])) break
        }
        if (start === i && !b.sure && !marked) continue
        return { start: start, subject: b.subject }
    }
    return null
}

// The ">" lines the message ends with, and the "On … wrote:" over them (one line, or two when it wrapped): their first
// line, or -1. Fewer than MIN_QUOTED quoted lines, with no "wrote:", don't count.
function trailing(lines) {
    let end = lines.length
    while (end > 0 && blank(lines[end - 1])) end--
    let start = end
    while (start > 0 && (QUOTED.test(lines[start - 1]) || blank(lines[start - 1]))) start--
    while (start < end && blank(lines[start])) start++
    if (start >= end) return -1
    let quoted = 0
    for (let i = start; i < end; i++) if (QUOTED.test(lines[i])) quoted++
    // The attribution: right above, or with one blank line between (Gmail's)
    let a = start - 1
    if (a >= 0 && blank(lines[a])) a--
    if (a >= 0 && WROTE.test(lines[a])) {
        // A long one wraps: the line above it is part of it when it starts the paragraph
        let b = a
        if (a >= 1 && !blank(lines[a - 1]) && !QUOTED.test(lines[a - 1]) && (a === 1 || blank(lines[a - 2]))) b--
        // Its date or address: "what she wrote:" in the message's own words is no attribution
        if (/\d|@/.test(lines.slice(b, a + 1).join(" "))) return b
    }
    return quoted >= MIN_QUOTED ? start : -1
}

// A forward's mark at the start of what would hide: its separator line, or an Outlook block whose subject is a forward's
function forwarded(lines) {
    let seen = 0
    for (let i = 0; i < lines.length && seen < 3; i++) {
        if (blank(lines[i])) continue
        seen++
        if (FORWARD_LINE.test(lines[i])) return true
        const b = block(lines, i)
        if (b) return FORWARD_SUBJECT.test(b.subject)
    }
    return false
}

// A plain-text message's own text and its quoted history: { own, quote }, or null when there is none or it isn't sure
function cut(text) {
    if (!text) return null
    const lines = text.split("\n")
    const o = outlook(lines), t = trailing(lines)
    const starts = [o ? o.start : -1, t].filter(s => s > 0)
    if (!starts.length) return null
    const start = Math.min.apply(null, starts)
    const own = lines.slice(0, start), quote = lines.slice(start)
    if (own.every(blank) || quote.every(blank)) return null
    // A forward above the quote: what follows it is the message forwarded, all of it in sight
    if (own.some(l => FORWARD_LINE.test(l)) || forwarded(quote)) return null
    if (o && o.start === start && FORWARD_SUBJECT.test(o.subject)) return null
    return { own: own.join("\n").replace(/\s+$/, ""), quote: quote.join("\n").replace(/^\s*\n/, "") }
}

// Text outside every <blockquote> after the first one closes: the pieces between them and after the last, read
// as text (nested ones counted, so a quote inside a quote isn't taken for an answer)
function answered(html, toText) {
    const tag = /<(\/?)blockquote\b/gi
    let depth = 0, closed = -1, m
    while ((m = tag.exec(html)) !== null) {
        if (m[1]) {
            if (depth > 0 && --depth === 0) closed = m.index
        } else {
            if (depth === 0 && closed >= 0 && !blank(toText(between(html, closed, m.index)))) return true
            depth++
        }
    }
    return depth === 0 && closed >= 0 && !blank(toText(between(html, closed, html.length)))
}
// From a </blockquote> to an index, without the end tag itself
function between(html, close, to) {
    const end = html.indexOf(">", close)
    return end < 0 || end >= to ? "" : html.slice(end + 1, to)
}

// Where an HTML mail's quote starts: the tags mail programs put there. Each found by a bounded search, so a hostile
// message costs no more than reading it (html.js's rule).
const MARKS = [
    // Gmail (gmail_quote, gmail_quote_container), Outlook on the web and new Outlook, Thunderbird, Yahoo
    /<(div|blockquote)\b[^>]{0,200}?\b(class|id)\s*=\s*["']?(gmail_quote|appendonsend|divRplyFwdMsg|moz-cite-prefix|yahoo_quoted|mail-editor-reference-message-container)\b/i,
    // Apple Mail, Thunderbird
    /<blockquote\b[^>]{0,200}?\btype\s*=\s*["']?cite\b/i,
    // Outlook on Windows: a div with a thin line on top over the header block
    /<div\b[^>]{0,200}?border:\s*none;\s*border-top:\s*solid\s+#(e1e1e1|b5c4df)/i
]
// Those of Outlook, which must be followed by its header block
const OUTLOOK_MARK = /appendonsend|divRplyFwdMsg|mail-editor-reference|border-top/i

// An HTML message's own part and its quote, as HTML: { own, quote }, or null. toText: HTML as plain text (Html.text),
// to check what each side says. The cut is at a tag's start: Qt reads the tags left open on either side.
function cutHtml(html, toText) {
    if (!html) return null
    let at = -1, mark = ""
    for (const re of MARKS) {
        const m = re.exec(html)
        if (m && (at < 0 || m.index < at)) { at = m.index; mark = m[0] }
    }
    if (at <= 0) return null
    const own = html.slice(0, at), quote = html.slice(at)
    const ownText = toText(own), quoteText = toText(quote)
    if (blank(ownText) || blank(quoteText)) return null
    if (ownText.split("\n").some(l => FORWARD_LINE.test(l))) return null
    const lines = quoteText.split("\n")
    if (forwarded(lines)) return null
    if (OUTLOOK_MARK.test(mark)) {
        // Sure only with the header block in its first lines (after the separator, which HTML draws as a line)
        const o = outlook(lines.slice(0, 6), true)
        if (!o) return null
    }
    // Own text between or after the quotes, outside every <blockquote>: answers written between the quoted lines
    // (Gmail's, Thunderbird's), which would fold with them. Not after Outlook's mark, whose history may hold an
    // earlier quote with more history after it.
    if (!OUTLOOK_MARK.test(mark) && answered(quote, toText)) return null
    return { own: own, quote: quote }
}
