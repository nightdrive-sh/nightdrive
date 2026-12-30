.pragma library

// An app's own names (its ref: links whose words are the id, "#6353": Markdown.refLinks and AppText.refs) as pills
// (AppText.refDone, #6369): their first character, a task's #, see-through, as RefMarks.qml draws an icon in its place
// (a #, or a check for one that is done), and the done ones dimmer. The characters stay as they were and the room is
// letter-spacing, so a text is as wide done or not, no icon is in what is selected or copied, and no line grows.

const REF = /<a href="ref:([^"]*)" style="([^"]*)">([^<]*)<\/a>/g

// em, along a pill: its padding, the icon, the gap to the number, and the padding at its other end
const LEFT = 0.45, ICON = 0.85, GAP = 0.18, RIGHT = 0.5

// A link's id when its words are that alone: one written by hand ("[see this](ref:#2)") is an ordinary link
function idOf(href, words) {
    try { return decodeURIComponent(href) === words && words.length > 1 && !/[&;]/.test(words) ? words : "" }
    catch (e) { return "" }             // no address: "%" alone
}

// The ids in html, each once
function ids(html) {
    const out = []
    html.replace(REF, (all, href, style, words) => {         // Quickshell's JS has no matchAll
        const id = idOf(href, words)
        if (id && out.indexOf(id) < 0) out.push(id)
        return all
    })
    return out
}

// html with its names as pills, those whose id is in done in dim. px: the text's size; hash: how wide its # is
function mark(html, done, dim, px, hash) {
    const lead = Math.max(0, Math.round((LEFT + ICON + GAP) * px - hash)), pad = Math.round(RIGHT * px)
    return html.replace(REF, (all, href, style, words) => {
        if (!idOf(href, words)) return all
        return `<a href="ref:${href}" style="${done.indexOf(words) >= 0 ? `color:${dim}; text-decoration:none` : style}">`
             + `<span style="color:transparent; letter-spacing:${lead}px">${words[0]}</span>${words.slice(1, -1)}`
             + `<span style="letter-spacing:${pad}px">${words.slice(-1)}</span></a>`
    })
}

// A selection's HTML (TextEdit.getFormattedText) without them, for the clipboard: a see-through # would be pasted so
function unmarked(html) {
    return html.replace(/\s*(?:color:\s*(?:transparent|rgba\(0,\s*0,\s*0,\s*0\)|#00000000)|letter-spacing:[^;"]*);?/g, "")
}
