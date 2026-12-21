.pragma library

// Claude's answer coming in a line at a time (#5579; word by word before, the demo's Pop of #5487). AskClaudeRevealer.qml
// keeps the time and AskClaudeAnswer.qml draws the newest lines fading and rising in; this is the text's side of it,
// kept apart so askclaude_reveal_test.py can check it.
// The lines are the Markdown source's (a paragraph, a list item, a heading, a row of code or of a table), cut whole, so
// the shown part is a Markdown prefix as a streamed one is, and AskClaudeMarkdown's ready() makes a half-done block
// (a code fence not yet closed) whole. Blank lines aren't steps of their own: they go with the line after them.

// The whole lines of a text with something on them. While it is still being written (streaming), the last one counts
// only once its line has ended: a line half-written waits for the rest
function count(md, streaming) {
    const lines = String(md).split("\n")
    if (streaming) lines.pop()      // the line being written ("" when the text ends with a newline)
    let n = 0
    for (const l of lines) if (/\S/.test(l)) n++
    return n
}

// The text up to the end of its n-th line with something on it, with nothing after it
function cut(md, n) {
    md = String(md)
    if (n <= 0) return ""
    const re = /[^\n]*\S[^\n]*/g
    let m, seen = 0
    while ((m = re.exec(md)) !== null)
        if (++seen === n) return md.slice(0, m.index + m[0].length).replace(/\s+$/, "")
    return md.replace(/\s+$/, "")
}
