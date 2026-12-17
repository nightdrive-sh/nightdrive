.pragma library

// A message's text and attachments from notmuch's JSON body (`notmuch show --format=json`), for Notmuch.qml (#4715).
// Every text part the sender meant to be read is kept, in order: Apple Mail and others send text, a picture, then more
// text in one multipart/mixed, and only the first part showed. A message forwarded as an attachment (message/rfc822)
// shows below the text with its headers, as compose.py writes a forward, its files join the others, and the message
// itself is a file too (Subject.eml) to open or save. A part a multipart/related's HTML shows by its Content-ID is
// left out only when it is a picture: a PDF there still gets its button.
// Tested by parts_test.py (Node).

// collect(body, toText) → { plain, html, files: [{ part, name, size }], invite, joined }
// joined: the text is more than one part (or a forwarded message's): format=flowed, which lib/flowed.py reads from one
// part's header, isn't undone on it, so a part that isn't flowed keeps its lines
// toText: an HTML text read as plain (Html.text), for a text in the middle that came only as HTML
function collect(body, toText) {
    const out = { files: [], invite: false, texts: 0, joined: false, toText: toText || (h => h) }
    const t = sequence(body || [], out, "")
    return { plain: t.plain, html: t.html, files: out.files, invite: out.invite, joined: out.joined }
}

const NONE = { plain: "", html: "" }

function node(part, out, parent) {
    const type = (part["content-type"] || "").toLowerCase()
    if (type === "message/rfc822" && Array.isArray(part.content)) return forwarded(part, out)
    if (Array.isArray(part.content))
        return type === "multipart/alternative" ? alternative(part.content, out, type) : sequence(part.content, out, type)
    // An invitation's own text/calendar part (in multipart/alternative, no file name), or an .ics attached
    if (type === "text/calendar" || type === "application/ics" || /\.ics$/i.test(part.filename || "")) out.invite = true
    const attached = part["content-disposition"] === "attachment"
    // A picture the HTML shows (multipart/related, by Content-ID) belongs to the HTML; any other part there is a file
    if (!attached && parent === "multipart/related" && part["content-id"] && type.indexOf("image/") === 0) return NONE
    const text = type === "text/plain" || type === "text/html"
    // A text part with a file name is the message's text only when it is the first: after that it is a file sent inline
    if (attached || part.filename && (!text || out.texts > 0)) {
        file(out, part.id, part.filename || "attachment", part["content-length"] || (typeof part.content === "string" ? part.content.length : 0) || -1)
        return NONE
    }
    if (!text) return NONE
    out.texts++
    return type === "text/plain" ? { plain: part.content || "", html: "" } : { plain: "", html: part.content || "" }
}

function file(out, part, name, size) { out.files.push({ part: part, name: name, size: size }) }

// The same text in two forms: plain from the first that has it, HTML from the last (the sender's preferred)
function alternative(list, out, type) {
    let plain = "", html = ""
    for (const p of list) {
        const t = node(p, out, type)
        if (t.plain && !plain) plain = t.plain
        if (t.html) html = t.html
    }
    return { plain: plain, html: html }
}

// Parts one after another (mixed, related and any other): each text, joined in order
function sequence(list, out, type) {
    const texts = list.map(p => node(p, out, type)).filter(t => t.plain || t.html)
    if (texts.length <= 1) return texts[0] || NONE
    out.joined = true
    return join(texts, out)
}

// Both forms of the joined text: a piece that has only one stands in the other as it reads
function join(texts, out) {
    const plain = texts.map(t => t.plain || out.toText(t.html)).filter(s => s.trim() !== "")
    const html = texts.some(t => t.html) ? texts.map(t => t.html || asHtml(t.plain)) : []
    return { plain: plain.map(s => s.replace(/\s+$/, "")).join("\n\n"), html: html.join("<br>") }
}

function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;") }
function asHtml(s) { return "<p>" + esc(s).replace(/\n/g, "<br>") + "</p>" }

// A message forwarded as an attachment: a file of its own (it opens or saves as .eml), and its text under the lines
// compose.py's forward writes, so a reply's quote folding (Compose.qml) knows it too
function forwarded(part, out) {
    const m = part.content[0] || {}
    const h = m.headers || {}
    const subject = (h.Subject || "").replace(/\s+/g, " ").trim()
    file(out, part.id, (subject.replace(/[\/\\:*?"<>|]/g, "_").slice(0, 80) || "message") + ".eml", -1)
    const inner = { files: out.files, invite: false, texts: 0, toText: out.toText }
    // (its own invite flag: an invitation forwarded inside isn't the outer message's to answer)
    const t = sequence(m.body || [], inner, "")
    const lines = ["---------- Forwarded message ----------"]
    for (const k of ["From", "Date", "Subject", "To", "Cc"])
        if (h[k]) lines.push(k + ": " + String(h[k]).replace(/\s+/g, " ").trim())
    const head = lines.join("\n")
    out.texts++
    out.joined = true
    return {
        plain: head + "\n\n" + (t.plain || out.toText(t.html)),
        html: t.html ? asHtml(head) + t.html : ""
    }
}
