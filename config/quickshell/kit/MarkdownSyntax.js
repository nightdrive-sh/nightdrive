.pragma library

// What the kit's three readers of Markdown share (#4775): Markdown.js (the reading view), LiveMarkdown.js (the editor's
// look) and MarkdownMarks.js (the editor's keys). One place, so a heading or a fence can't read one way in the view and
// another in the editor.

// Text into HTML; quotes too, so the same text can go into an attribute
function escape(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
}

// The column an indent reaches (a list marker's), a tab as four
function columns(indent) {
    let n = 0
    for (const ch of indent) n = ch === "\t" ? n + 4 - n % 4 : n + 1
    return n
}

// A #tag's letters, by lib/tags.py's pattern: keep the two alike. QML's JavaScript has no \p{L}: a letter is Latin
// (with its accents), Greek or Cyrillic, as there.
const L = "A-Za-z\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F\u0370-\u03FF\u0400-\u04FF"

const FENCE = /^\s*(```|~~~)/                 // a code block's opening or closing line
const HEADING = /^( {0,3}#{1,6}[ \t]+)/       // a heading's mark, the space after it included
const QUOTE = /^([ \t]*>[ \t]?)+/             // a quote's marks, nested ones included
