.pragma library

// Which of an app's own names (its ref: links, Markdown.refLinks and AppText.refs) a text has, and the look of those
// that are done (AppText.refDone, #6369): dimmer, their first character (a task's #) see-through, as RefMarks.qml draws
// a check over it. The characters stay as they were, so the text is as wide done or not, and nothing of the check is in
// a selection, in what is copied or in the middle click's paste.

const REF = /<a href="ref:([^"]*)" style="([^"]*)">([^<]*)<\/a>/g
// With what stands right before it, a space too; not a tag's end or an entity's
const REF_AFTER = /([^>;]?)<a href="ref:([^"]*)" style="([^"]*)">([^<]*)<\/a>/g

// The ids of the ref: links in html, each once
function ids(html) {
    const out = []
    html.replace(REF, (all, href) => {         // Quickshell's JS has no matchAll
        const id = decodeURIComponent(href)
        if (out.indexOf(id) < 0) out.push(id)
        return all
    })
    return out
}

const spaced = (s, px) => `<span style="letter-spacing:${px}px">${s}</span>`

// html with the links whose id is in done in dim; pad: px kept free at each end of every one, for its pill: after its
// last character, and after what stands before it. A name with an escaped
// character (&amp;) is left as it is: its first and last characters aren't one here
function mark(html, done, dim, pad) {
    return html.replace(REF_AFTER, (all, before, href, style, words) => {
        if (words.length < 2 || words.indexOf("&") >= 0) return all
        const is = done.indexOf(decodeURIComponent(href)) >= 0
        const first = is ? `<span style="color:transparent">${words[0]}</span>` : words[0]
        const rest = pad ? words.slice(1, -1) + spaced(words.slice(-1), pad) : words.slice(1)
        return (before && pad ? spaced(before, pad) : before)
             + `<a href="ref:${href}" style="${is ? `color:${dim}; text-decoration:none` : style}">${first}${rest}</a>`
    })
}
