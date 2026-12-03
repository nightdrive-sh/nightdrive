.pragma library

// The lines' height of rich text in a TextEdit, which has no lineHeight of its own: Qt reads CSS line-height on a
// block (p, li, td, div …), but a block inside another doesn't take it from its parent (a td never, a nested div or p
// only partly), so it goes into each block's own style, before the declarations already there (a sender's own
// line-height stays). AppText (Markdown's p, li and task boxes' td) and Mail's and Inbox's message text share it, so
// both read with the air of Notes' reading view (READ, MarkdownDoc's 135 %, #4344).

// Notes' reading view: long text to read
var READ = 1.35

// The blocks of our own Markdown (Markdown.js): paragraphs, items, the task boxes' table
var OWN = "p|li|td"
// Any HTML's blocks: a mail's, whatever its sender wrote
var ANY = "p|li|td|th|div|h[1-6]|blockquote|dd|dt|pre|body"

// "line-height:135%;", or "" for 1 (nothing to add)
function css(h) {
    return h !== 1 ? "line-height:" + Math.round(h * 100) + "%;" : ""
}

// html with css(h) in the style of each of blocks' tags (OWN by default)
function styled(html, h, blocks) {
    const add = css(h)
    if (!add) return html
    const tags = blocks || OWN
    return html.replace(new RegExp("<(" + tags + ")(\\s[^>]*?\\bstyle\\s*=\\s*)([\"'])", "gi"),
                        (m, tag, rest, q) => "<" + tag + rest + q + add)
               .replace(new RegExp("<(" + tags + ")(?=[\\s>/])(?![^>]*\\bstyle\\s*=)", "gi"),
                        (m, tag) => "<" + tag + " style=\"" + add + "\"")
}

// Any HTML (a mail's, or lines joined with <br>) at h: each of its blocks, and the text outside them in a div of its own
function whole(html, h) {
    const add = css(h)
    if (!add) return html
    return "<div style=\"" + add + "\">" + styled(html, h, ANY) + "</div>"
}
