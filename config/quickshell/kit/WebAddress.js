.pragma library

// Where a bare web address in text starts and ends (#6205, #6206): "https://…" written as it is, as Claude lists its
// sources. One rule for the reading view (Markdown.js), the editor (LiveMarkdown.js), plain text (AppText.qml) and
// Companion's pages, which read this file as it is (config/companion/web/weblinks.js), so plain JavaScript, no QML.
// What a link looks like is each reader's own. Only http and https.
//
// The text is as written, or escaped: HTML's, where an address holds & as &amp; (and ' as &#39;), while &lt; &gt; and
// &quot; end it, as < > and " do in the text as written. So do a space and the control characters the readers leave as
// placeholders or masks for what they have taken already.
const START = "https?:\\/\\/(?=[a-z0-9\\[\\u00c0-\\u1fff\\u3040-\\ud7ff])"      // a host: a letter (an ä, a 日), not "https://…"
const WRITTEN = START + "[^\\s<>\"\\u0000-\\u001f]+"
const ESCAPED = START + "(?:&amp;|&#39;|[^\\s<>\"&\\u0000-\\u001f])+"
const BEFORE = "(^|[^a-z0-9])"                      // not the end of another word or scheme
const BARE = new RegExp(BEFORE + "(" + WRITTEN + ")", "gi")
const BARE_ESCAPED = new RegExp(BEFORE + "(" + ESCAPED + ")", "gi")
// Markdown's <https://…>: the address between the brackets whole (the first group). g: for replace(); exec() sets lastIndex
const ANGLED = new RegExp("<(" + WRITTEN + ")>", "gi")
const ANGLED_ESCAPED = new RegExp("&lt;(" + ESCAPED + ")&gt;", "gi")

const END = /(?:[.,:;!?'’”»…]|([*_~])\1*|[)\]])$/
const END_ESCAPED = /(?:&#39;|[.,:;!?'’”»…]|([*_~])\1*|[)\]])$/

function count(s, c) { return s.split(c).length - 1 }

// Where the address ends: a sentence's mark after it isn't its own, nor a bracket it didn't open ("(see https://…)"),
// while one it did is (Wikipedia's Mercury_(planet)). A * _ or ~ at its end closes the text's bold or italic, unless
// the address has the same mark earlier (https://…/_name_) and none stands right before it (before)
function ownEnd(url, before, escaped) {
    for (;;) {
        const m = escaped && /&amp;$/.test(url) ? null : (escaped ? END_ESCAPED : END).exec(url)
        if (!m) return url
        const end = m[0], rest = url.slice(0, -end.length)
        if (end === ")" && count(url, "(") >= count(url, ")")) return url
        if (end === "]" && count(url, "[") >= count(url, "]")) return url
        if (/^[*_~]/.test(end) && rest.includes(end[0]) && before !== end[0]) return url
        url = rest
    }
}

// The text cut at its addresses: [text, address, text, address, …, text], every character kept, so an odd one is an
// address and the lengths before it are its place
function split(text, escaped) {
    const re = escaped ? BARE_ESCAPED : BARE, parts = []
    let at = 0, m
    for (re.lastIndex = 0; (m = re.exec(text));) {
        const from = m.index + m[1].length, url = ownEnd(m[2], m[1], escaped)
        parts.push(text.slice(at, from), url)
        at = from + url.length
    }
    parts.push(text.slice(at))
    return parts
}
