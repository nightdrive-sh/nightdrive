.pragma library
// Whether a notification handed to Notifs.qml is one it has seen already (#4758): kept apart from the server so a Node
// test (notif_same_test.py) checks the decisions that set off a signal, a sound and a popup.
// A row is Notifs.qml's history row; n is { id, summary, body } as the server gives it (body raw, a webapp's site line
// still in it), shown the body the row shows (bodyOf: a webapp's without that line).

// The same notification again: a replacement that changed nothing, or one still open when Quickshell reloaded (the
// server keeps it and hands it over again). The raw body counts: a webapp's row shows the text without its site line,
// so comparing that to the raw body called every reload a new one, announced it on the bus and popped it up again.
// A row saved before rawBody existed has only its shown body.
function same(prev, n, shown) {
    if (!prev || prev.summary !== n.summary) return false
    return prev.rawBody !== undefined ? prev.rawBody === n.body : prev.body === shown || prev.body === n.body
}

// The earlier row this one replaces: the same stack tag, or else the same text and picture (in the history, or a
// transient popup). The picture counts: each screenshot says the same words but is a different picture of its own.
function twin(rows, row) {
    return rows.find(h => h.uid !== row.uid && h.app === row.app
        && (row.tag ? h.tag === row.tag
                    : h.summary === row.summary && h.body === row.body && (h.image || "") === row.image)) || null
}

// What it sets off. old: the server's own replacement (same id, still open here); prev: the history row with its id;
// shownAtReload: the uids that had a popup when Quickshell reloaded. A reload hands over every open notification again:
// none of them is news, and only those that were showing get their popup back.
function decide(old, prev, isSame, tw, row, shownAtReload) {
    const reloaded = !old && !!prev && isSame
    return {
        announce: !isSame,
        chime: !old && !prev && !(tw && row.tag),
        popup: !(reloaded && shownAtReload.indexOf(row.uid) < 0)
    }
}
