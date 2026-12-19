.pragma library

// Claude's answer coming in word by word, as the demo's Pop does (docs/demos/ask-claude/index.html, #5487): each word
// fades in after the one before. AskClaudeRevealer.qml keeps the time; this is the text's side of it, kept apart so
// askclaude_reveal_test.py can check it.
// The words are cut from the Markdown source (cut), so the shown part is a Markdown prefix as a streamed one is, and
// AskClaudeMarkdown's ready() makes its half-done tail whole. The newest words then fade by their age in the HTML
// (fade): Qt's rich text has no opacity, so each one gets its colour with an alpha.

// The words of a text: runs of anything but white space
function count(md) {
    const m = String(md).match(/\S+/g)
    return m ? m.length : 0
}

// The text up to its n-th word, with no white space after it
function cut(md, n) {
    md = String(md)
    if (n <= 0) return ""
    const re = /\S+/g
    let m, seen = 0
    while ((m = re.exec(md)) !== null)
        if (++seen === n) return md.slice(0, m.index + m[0].length)
    return md.replace(/\s+$/, "")
}

// Tags that open nothing: no colour to push for them
var VOID = { br: 1, img: 1, hr: 1, col: 1, meta: 1, input: 1 }

// A colour (#rrggbb or #aarrggbb) as Qt's #aarrggbb with alpha a (0-1) on top of its own
function withAlpha(colour, a) {
    let hex = String(colour).trim().replace(/^#/, "")
    let own = 255
    if (hex.length === 3) hex = hex.split("").map(ch => ch + ch).join("")
    if (hex.length === 8) { own = parseInt(hex.slice(0, 2), 16); hex = hex.slice(2) }
    if (!/^[0-9a-fA-F]{6}$/.test(hex)) return null
    const alpha = Math.max(0, Math.min(255, Math.round(own * a)))
    return "#" + (alpha < 16 ? "0" : "") + alpha.toString(16) + hex.toLowerCase()
}

// The colour a tag sets for its insides, or null: style="…color:X…" or color="X" (not background-color)
function tagColour(tag) {
    const st = /style="([^"]*)"/.exec(tag)
    if (st) {
        const c = /(?:^|;)\s*color\s*:\s*([^;]+)/.exec(st[1])
        if (c) return c[1].trim()
    }
    const at = /\scolor="([^"]+)"/.exec(tag)
    return at ? at[1] : null
}

// The HTML with its last alphas.length words faded: alphas[0] for the last word, alphas[1] the one before, … (each
// 0-1). base: the text's own colour, where no tag gives one. Tags and entities are left whole.
function fade(html, base, alphas) {
    if (!alphas || !alphas.length) return html
    const parts = String(html).split(/(<[^>]*>)/)
    // Each text part's colour, as the tags before it leave it
    const stack = [base], colours = []
    for (let i = 0; i < parts.length; i++) {
        const s = parts[i]
        if (i % 2) {
            const name = (/^<\/?\s*([a-zA-Z0-9]+)/.exec(s) || [])[1]
            if (!name) continue
            if (s.startsWith("</")) { if (stack.length > 1) stack.pop() }
            else if (!VOID[name.toLowerCase()] && !s.endsWith("/>")) stack.push(tagColour(s) || stack[stack.length - 1])
        } else colours[i] = stack[stack.length - 1]
    }
    // From the end: the words of the text parts, the newest first
    let left = alphas.length, k = 0
    for (let i = parts.length - 1; i >= 0 && left > 0; i -= 1) {
        if (i % 2 || parts[i] === "") continue
        const bits = parts[i].split(/(\s+)/)
        for (let j = bits.length - 1; j >= 0 && left > 0; j--) {
            if (bits[j] === "" || /^\s+$/.test(bits[j])) continue
            const c = withAlpha(colours[i], alphas[k])
            if (c) bits[j] = '<span style="color:' + c + '">' + bits[j] + "</span>"
            k++; left--
        }
        parts[i] = bits.join("")
    }
    return parts.join("")
}
