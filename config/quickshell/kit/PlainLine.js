.pragma library

// A line of Markdown as plain words, for a place that shows one line as it is (#6200): Tasks' second line under a title
// (Status.js subline), Today's "Waits for you". Companion's page has this same file (config/companion/lib/sharedjs.py),
// so plain JavaScript, no QML. Bold, italic, struck out, code's backticks, a link's address and what begins a line (a
// list, a heading, a quote, a box) go. Ordinary text stays: snake_case, 2 * 3, #6188, src/*.js, __init__.py. The line
// may be a cut one ("…") or one of several a mark spans, so a mark without its pair goes too where it can't be text.

const FENCE = /^\s*(?:`{3,}|~{3,})\s*[\w+-]*\s*$/
const RULE = /^\s*([-*_])(?:\s*\1){2,}\s*$/
// "28. joulukuuta" is a day, not the 28th of a list
const LEAD = /^\s*(?:>(?!=)|#{1,6}\s+|[-*+]\s+|\d{1,9}[.)]\s+(?!\S*kuu(?:ta|n|ssa)?(?:\s|$))|\[[ xX]\]\s+)/
// What a mark opens after and closes before: a path's or a name's own * and _ have a letter, / or . there
const BEFORE = "(^|[\\s(\\[{\"'“”‘’«»–—:*_~])"
const AFTER = "(?=$|[\\s)\\]}\"'“”‘’«»–—:;,!?…*_~]|\\.(?!\\w))"
const ESCAPED_OR_CODE = /\\([\\`*_{}\[\]()#+.!>~|-])|(`+)([^`](?:.*?[^`])?)\2(?!`)/g
const LINK = /!?\[([^\[\]]*)\]\((?:[^()]|\([^()]*\))*\)/g
const CUT_LINK = /!?\[([^\[\]]+)\]\((?:[^()]|\([^()]*\))*$/
const ADDRESS = /<(https?:\/\/[^\s<>]+)>/g
// Bold may end within a word ("**Tasks**in"), so only its start is held to BEFORE
const BOLD = new RegExp(BEFORE + "\\*\\*(?=[^\\s/])(.*?[^\\s])\\*\\*(?!\\*)", "g")
const BOLD_LOW = new RegExp(BEFORE + "__(?=[^\\s/])(.*?[^\\s])__" + AFTER, "g")
// Bold has gone by then, so a mark beside another isn't italic: __init__.py
const ONE_BEFORE = BEFORE.replace("*_~", ""), ONE_AFTER = AFTER.replace("*_~", "")
const ITALIC = new RegExp(ONE_BEFORE + "\\*(?=[^\\s*/.])([^*]*[^\\s*])\\*" + ONE_AFTER, "g")
const ITALIC_LOW = new RegExp(ONE_BEFORE + "_(?=[^\\s_/.])(.*?[^\\s_])_" + ONE_AFTER, "g")
const STRUCK = /~~(?=\S)(.*?\S)~~/g
// Without a pair: bold's anywhere it could open or close, the single ones only in a line that was cut
const OPEN_BOLD = new RegExp(BEFORE + "(?:\\*\\*|~~)(?=[^\\s*/])", "g")
const CLOSE_BOLD = new RegExp("([^\\s*/])(?:\\*\\*|~~)" + AFTER, "g")
const OPEN_ONE = new RegExp(BEFORE + "[*_]{1,2}(?=[^\\s*_/.])", "g")

function line(text) {
    let s = String(text || "")
    if (FENCE.test(s) || RULE.test(s)) return ""
    for (let was = ""; was !== s; ) { was = s; s = s.replace(LEAD, "") }
    // What code and escapes hold is text, whatever marks it has: aside until the rest is done
    const kept = []
    s = s.replace(/\u0000/g, "").replace(ESCAPED_OR_CODE, (all, escaped, ticks, code) =>
        "\u0000" + (kept.push(escaped || code.trim()) - 1) + "\u0000")
    s = s.replace(/`/g, "").replace(LINK, "$1").replace(CUT_LINK, "$1").replace(ADDRESS, "$1")
    if (/…\s*$/.test(s)) s = s.replace(/!?\[([^\[\]]*…\s*)$/, "$1").replace(/(?:[*~]+|(^|\s)_+)…\s*$/, "$1…")
    s = s.replace(BOLD, "$1$2").replace(BOLD_LOW, "$1$2").replace(STRUCK, "$1")
         .replace(ITALIC, "$1$2").replace(ITALIC_LOW, "$1$2")
         .replace(OPEN_BOLD, "$1").replace(CLOSE_BOLD, "$1")
    if (/…\s*$/.test(s)) s = s.replace(OPEN_ONE, "$1")
    return s.replace(/\u0000(\d+)\u0000/g, (all, i) => kept[i]).trim()
}
