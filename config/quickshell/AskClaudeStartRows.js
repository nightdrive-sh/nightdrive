.pragma library

// What Ask Claude's list of earlier requests (AskClaudeStart.qml) lists and what its keys do there, apart from the QML
// so a test can run it (askclaude_start_test.py). Since #5508 it is your last requests alone, as rows in the
// conversation's card: no Try, heading or key hints. Since #5611 it is Ask Claude's one history: ↑ in the empty field
// and ⌘H open it alike, and the card's separate history list (AskClaudeHistory.qml) is gone.

var MAX = 3   // the requests in view at first (↑)
var VIEW = 8  // in view once older ones are asked for (a second ↑ on the top row, the wheel at the top, ⌘H): then it scrolls

// convs: `ask-claude list --json`, the newest first. Not the one open now (none, at a start): the card shows it already.
// One in a window of its own (#4502) is listed, as the old history did: Enter brings its window forward
function rows(convs, openId) {
    return (convs || []).filter(c => c && typeof c.id === "string" && c.id !== openId)
}

// The rows as the card lists them (#5569): the newest at the foot, nearest the field, the older ones above it
function shown(all, count) {
    return (all || []).slice(0, count).reverse()
}

// How many rows are in view (the rest scroll, #5611): MAX at first, VIEW once grown, never more than there are
function inView(n, grown) {
    return Math.min(n, grown ? VIEW : MAX)
}

// A key while the rows have the keys: "up", "down" (↓ past the last gives the keys back), "pageup", "pagedown",
// "first", "last", "choose", "back" (Esc or ⌘H: the field alone again), "type" (a letter, which goes on in the field),
// or "" (not the list's). key: the Qt key's name (Up, Down, Tab, Return, Enter, Escape, J, K, H, PageUp, PageDown,
// Home, End), text: what it types, cmd: Ctrl or ⌘ held
function action(key, text, cmd) {
    if (key === "Up" || (!cmd && key === "K")) return "up"
    if (key === "Down" || key === "Tab" || (!cmd && key === "J")) return "down"
    if (key === "PageUp") return "pageup"
    if (key === "PageDown") return "pagedown"
    if (key === "Home") return "first"
    if (key === "End") return "last"
    if (key === "Return" || key === "Enter") return "choose"
    if (key === "Escape" || (cmd && key === "H")) return "back"
    if (!cmd && text !== "" && text >= " ") return "type"
    return ""
}

// Where the keys go next from current among n rows: -1 gives them back to the field
function step(current, by, n) {
    const next = current + by
    return next >= n ? -1 : Math.max(0, next)
}
