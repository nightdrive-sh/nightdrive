.pragma library

// What a tool call Claude waits to be allowed would do, whole, as the permission card shows it (ClaudePermit.qml):
// Allow allows all of it, so all of it is there to read (#4705). The card showed one field (the command, a file's path)
// cut at six lines: a Write's content, an Edit's change and a tool's other fields went unseen.
// Plain text: a Write's file and its content, an Edit's file and its change as - and + lines, any other tool's main
// field (a command, a path, an address) and then its other fields, one "name: value" each.

// The field that says what a call does, first among those it has
const MAIN = ["command", "file_path", "notebook_path", "path", "url", "pattern", "query"]

function value(v) {
    return typeof v === "string" ? v : JSON.stringify(v, null, 2)
}

// Each line of s after its sign: the removed and the added of a change
function signed(sign, s) {
    return String(s === undefined ? "" : s).split("\n").map(l => sign + " " + l).join("\n")
}

function change(e) {
    return signed("-", e.old_string) + "\n" + signed("+", e.new_string) + (e.replace_all ? "\n(every match)" : "")
}

// The fields left over, one "name: value" each; skip: those already shown
function rest(input, skip) {
    return Object.keys(input).filter(k => !skip.includes(k) && input[k] !== undefined && input[k] !== null
                                          && input[k] !== "")
        .map(k => k + ": " + value(input[k]))
}

function main(input) {
    return MAIN.find(k => typeof input[k] === "string" && input[k] !== "") || ""
}

// ask: { tool, input } (runs.asking); "" for none
function text(ask) {
    if (!ask) return ""
    const i = ask.input || {}
    const parts = []
    let shown = []
    if (ask.tool === "Write" && i.file_path !== undefined) {
        parts.push(i.file_path, "", value(i.content === undefined ? "" : i.content))
        shown = ["file_path", "content"]
    } else if (ask.tool === "Edit" && i.file_path !== undefined) {
        parts.push(i.file_path, "", change(i))
        shown = ["file_path", "old_string", "new_string", "replace_all"]
    } else if (ask.tool === "MultiEdit" && Array.isArray(i.edits)) {
        parts.push(i.file_path || "")
        for (const e of i.edits) parts.push("", change(e || {}))
        shown = ["file_path", "edits"]
    } else {
        const k = main(i)
        if (k) parts.push(value(i[k]))
        shown = k ? [k] : []
    }
    const more = rest(i, shown)
    if (more.length && parts.length) parts.push("")
    for (const m of more) parts.push(m)
    return parts.join("\n")
}
