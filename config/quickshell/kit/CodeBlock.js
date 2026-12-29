.pragma library

// A fenced code block's text, as it is shown and copied (#6216): Claude writes a command under a list's item with the
// fence and its lines indented to the item's text, and that indent was in the box and in what was copied. Companion's
// page has this same file (config/companion/lib/sharedjs.py), so plain JavaScript, no QML.

const TAB = 4

// The line without its first columns of indent, or without what it has of them. A tab goes to the next stop; one that
// goes past the columns leaves the rest as spaces.
function outdent(line, columns) {
    let at = 0, i = 0
    for (; i < line.length && at < columns; i++) {
        if (line[i] === " ") at++
        else if (line[i] === "\t") at += TAB - at % TAB
        else break
    }
    return " ".repeat(Math.max(0, at - columns)) + line.slice(i)
}

// fence: the opening line; lines: those inside the block. First the fence's own indent goes from each line (CommonMark's
// rule: a line with less loses what it has), then the indent every line still shares. Never line by line: what one
// line has over the others is the code's own (Python, YAML, a continued line). A blank line doesn't count.
function text(fence, lines) {
    let columns = 0
    for (const ch of /^\s*/.exec(fence)[0]) columns += ch === "\t" ? TAB - columns % TAB : 1
    const own = lines.map(line => outdent(line, columns))
    let shared = null
    for (const line of own) {
        if (!line.trim()) continue
        const indent = /^[ \t]*/.exec(line)[0]
        if (shared === null) shared = indent
        while (!indent.startsWith(shared)) shared = shared.slice(0, -1)
    }
    return own.map(line => line.startsWith(shared || "") ? line.slice((shared || "").length) : "").join("\n")
}
