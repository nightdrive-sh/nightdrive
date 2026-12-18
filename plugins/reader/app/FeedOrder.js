.pragma library

// The feeds' order and the sidebar's share of them (#5457). Tens or hundreds of feeds as rows pushed the library far
// down the sidebar, so it shows a few and the Feeds page (FeedsPage.qml) has them all, in the same order.

// How many feeds the sidebar shows; the rest are behind its More row
const SIDEBAR_MAX = 8

// The feeds' ids: those with new stories first, then the rest; in each, the one whose newest story came last first.
// A feed with no stories yet (just added, or failing) goes last; ties keep the feeds' own order, by their place, as
// Quickshell's JavaScript doesn't sort stably
function order(feeds) {
    const has = f => (f.unread || 0) > 0 ? 1 : 0
    return feeds.map((f, i) => ({ f: f, i: i }))
        .sort((a, b) => (has(b.f) - has(a.f)) || ((b.f.newest || 0) - (a.f.newest || 0)) || (a.i - b.i)).map(x => x.f.id)
}

// { ids, left }: the feeds the sidebar shows, in order, and how many it leaves out. The picked feed stays in sight
// even when it isn't among the first ones: after them, so the others don't move
function sidebar(ids, picked, max) {
    const n = max === undefined ? SIDEBAR_MAX : max
    const shown = ids.slice(0, n)
    if (picked && ids.indexOf(picked) >= n) shown.push(picked)
    return { ids: shown, left: ids.length - shown.length }
}
