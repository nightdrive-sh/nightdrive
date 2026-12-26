.pragma library

// A story read in the window (opened, or picked beside the pane): the store's items and feeds as lib/reader.py's view
// will give them once the mark is written, so New's count and the feed's go down at once and not at the next fetch
// (#5439). The window's lists are built again from the items (shell.qml filter()), so the read is kept there too.

// New's count: what New lists unread. reader.py's rank gives a score only to the unread stories of its window
// (rank.score_all)
function newCount(items) {
    return items.filter(x => x.score > 0 && !x.read).length
}

// { items, feeds } with story id read, its feed's unread one less; null when it was read already (a second open). Its
// score goes as in the view: with it kept, New picked anew listed it still, though only what was read since stays there
// (shell.qml's readNow), and it was missing from the place kept for the next start (#6068)
function markRead(items, feeds, id) {
    const it = items.find(x => x.id === id)
    if (!it || it.read) return null
    return {
        items: items.map(x => x.id === id ? Object.assign({}, x, { read: true, score: 0 }) : x),
        feeds: feeds.map(f => f.id === it.feed ? Object.assign({}, f, { unread: Math.max(0, (f.unread || 0) - 1) }) : f)
    }
}
