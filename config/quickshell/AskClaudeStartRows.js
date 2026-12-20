.pragma library

// What Ask Claude's start (AskClaudeStart.qml) lists and what its keys do there, apart from the QML so a test can run
// it (askclaude_start_test.py). Since #5508 the start is your last requests alone, as rows in the conversation's card:
// no Try, heading or key hints.

var MAX = 3   // the requests listed at first
var MORE = 5  // added above them each time ↑ on the top row, or the wheel at the top, asks for older ones (#5569)

// convs: `ask-claude list --json`, the newest first. Not the one open now (none, at a start) nor one in a window of its
// own (#4502); kept(id): whether one is
function rows(convs, openId, kept, max) {
    return (convs || []).filter(c => c && typeof c.id === "string" && c.id !== openId && !kept(c.id))
                        .slice(0, max === undefined ? MAX : max)
}

// The rows as the card lists them (#5569): the newest at the foot, nearest the field, the older ones above it
function shown(all, count) {
    return (all || []).slice(0, count).reverse()
}

// How many to list once older ones are asked for: MORE more, as far as there are
function grow(count, total) {
    return Math.min(total, Math.max(count, Math.min(count + MORE, total)))
}

// A key while the rows have the keys: "up", "down" (↓ past the last gives the keys back), "choose", "back" (Esc: the
// field alone again), "type" (a letter, which goes on in the field), or "" (not the start's). j k as the history's
// (AskClaudeHistory), the arrows, Tab and Enter as before.
// key: the Qt key's name (Up, Down, Tab, Return, Enter, Escape, J, K…), text: what it types, cmd: Ctrl or ⌘ held
function action(key, text, cmd) {
    if (key === "Up" || (!cmd && key === "K")) return "up"
    if (key === "Down" || key === "Tab" || (!cmd && key === "J")) return "down"
    if (key === "Return" || key === "Enter") return "choose"
    if (key === "Escape") return "back"
    if (!cmd && text !== "" && text >= " ") return "type"
    return ""
}

// Where the keys go next from current among n rows: -1 gives them back to the field
function step(current, by, n) {
    const next = current + by
    return next >= n ? -1 : Math.max(0, next)
}
