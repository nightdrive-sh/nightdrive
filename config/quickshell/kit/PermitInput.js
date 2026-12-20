.pragma library

// What a tool call Claude waits to be allowed would do, whole, as the permission card shows it (ClaudePermit.qml):
// Allow allows all of it, so all of it is there to read (#4705). The card showed one field (the command, a file's path)
// cut at six lines: a Write's content, an Edit's change and a tool's other fields went unseen.
// Plain text: a Write's file and its content, an Edit's file and its change as - and + lines, any other tool's main
// field (a command, a path, an address) and then its other fields, one "name: value" each.
// Above it the card says in words what the call is for (#5530): heading() the kind of thing ("Claude asks to run a
// command"), title() what it does, a Bash call's own description (said in the user's language, chat.py's rule) or the
// file's name, the page, the app's tool. A long command was all the card had to read, its description under it as a
// raw field. The description is the title, so text() leaves it out; everything else Allow allows is still there.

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

// A path's last part: the file a call is about
function base(p) {
    const s = String(p || "").replace(/\/+$/, "")
    return s.slice(s.lastIndexOf("/") + 1) || s
}

function host(u) {
    const m = /^[a-z]+:\/\/([^/?#]+)/i.exec(String(u || ""))
    return m ? m[1] : String(u || "")
}

// mcp__server__tool: [server, tool], words for both ("nightdrive", "mail send"); null for Claude Code's own
function mcp(tool) {
    const m = /^mcp__(.+?)__(.+)$/.exec(tool || "")
    return m ? [m[1].replace(/[_-]+/g, " "), m[2].replace(/[_-]+/g, " ")] : null
}

function upper(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s }

// The line over the title: what kind of thing Claude asks to do
function heading(ask) {
    if (!ask) return ""
    const t = ask.tool || ""
    const kinds = { Bash: "run a command", Edit: "change a file", MultiEdit: "change a file", NotebookEdit: "change a notebook",
                    Write: "write a file", Read: "read a file", WebFetch: "open a web page", WebSearch: "search the web",
                    Grep: "search files", Glob: "find files" }
    const m = mcp(t)
    return "Claude asks to " + (kinds[t] || (m ? "use " + upper(m[0]) : "use " + t))
}

// Only where it is a label the call doesn't use (Claude Code's Bash, Agent and Task): an MCP tool's description (an
// issue's body) is what Allow sends, so it stays whole in the input, never a title cut at three lines (review, #5530)
const LABELLED = ["Bash", "Agent", "Task"]

function hasDescription(ask) {
    const i = ask.input || {}
    return LABELLED.includes(ask.tool) && typeof i.description === "string" && i.description.trim() !== ""
}

// What the call does, in words: its description when it has one, else what its tool and main field say
function title(ask) {
    if (!ask) return ""
    const i = ask.input || {}
    if (hasDescription(ask)) return upper(i.description.trim())
    const t = ask.tool || ""
    const file = base(i.file_path || i.notebook_path || i.path)
    if (t === "Bash") return "Run a command"
    if ((t === "Edit" || t === "MultiEdit" || t === "NotebookEdit") && file) return "Change " + file
    if (t === "Write" && file) return "Write " + file
    if (t === "Read" && file) return "Read " + file
    if (t === "WebFetch" && i.url) return "Open " + host(i.url)
    if (t === "WebSearch" && i.query) return "Search the web for “" + i.query + "”"
    if (t === "Grep" && i.pattern) return "Search files for “" + i.pattern + "”"
    if (t === "Glob" && i.pattern) return "Find files matching " + i.pattern
    const m = mcp(t)
    return m ? upper(m[1]) : t
}

// ask: { tool, input } (runs.asking); "" for none
function text(ask) {
    if (!ask) return ""
    const i = ask.input || {}
    const parts = []
    let shown = hasDescription(ask) ? ["description"] : []     // the title says it
    if (ask.tool === "Write" && i.file_path !== undefined) {
        parts.push(i.file_path, "", value(i.content === undefined ? "" : i.content))
        shown = shown.concat(["file_path", "content"])
    } else if (ask.tool === "Edit" && i.file_path !== undefined) {
        parts.push(i.file_path, "", change(i))
        shown = shown.concat(["file_path", "old_string", "new_string", "replace_all"])
    } else if (ask.tool === "MultiEdit" && Array.isArray(i.edits)) {
        parts.push(i.file_path || "")
        for (const e of i.edits) parts.push("", change(e || {}))
        shown = shown.concat(["file_path", "edits"])
    } else {
        const k = main(i)
        if (k) parts.push(value(i[k]))
        if (k) shown.push(k)
    }
    const more = rest(i, shown)
    if (more.length && parts.length) parts.push("")
    for (const m of more) parts.push(m)
    return parts.join("\n")
}
