import QtQuick
import qs.kit

// Podcasts' keys: the shared ones from the kit's AppKeys, here what they do. The player's work wherever the keys are, the
// sidebar and Now playing too.
AppKeys {
    id: root
    required property var win
    readonly property var acts: win.acts
    readonly property var player: win.player
    app: "podcasts"
    onNavPicked: i => win.showRow(i)

    readonly property var row: rows[index] || null
    readonly property bool episodes: !win.finder
    // A suggestion's keys are its newest episode's: p plays it before subscribing
    // Now playing covers the lists: what is done there is done to what plays, and what moves in a list waits
    readonly property bool over: win.nowOpen
    readonly property var still: () => {}
    function those() { return over ? win.playingRow : episodes ? targets() : win.view === "foryou" && row ? [row.newest] : [] }
    function after(f) { return () => { const t = those(); if (t.length) { f(t); clearMarks() } } }

    readonly property var both: ({
        search: () => win.search(), reload: () => win.fetch(), settings: () => win.openSettings(),
        undo: () => win.toast.act(), quit: () => win.quit()
    })
    does: Object.assign({}, both, over ? ({
        close: () => win.nowOpen = false, back: () => win.nowOpen = false,
        move: still, ends: still, open: still, select: still, panes: still, views: still, stepView: still, sidebar: still
    }) : Object.assign({
        open: r => { if (r) win.openRow(r) },
        "delete": rs => { if (episodes && rs.length) { acts.unqueue(rs); clearMarks() } },
        back: () => win.back() ? undefined : pass,
        close: () => markedCount || !win.back() ? pass : undefined
    }, win.view === "episode" ? { move: d => win.scrollPage(d) } : {}))
    navDoes: ({ "delete": i => win.unsubscribeRow(i) })
    readonly property var playing: ({
        Space: () => player.toggle(), "←": () => player.skip(-win.skipBack), "→": () => player.skip(win.skipOn),
        n: () => win.showNow()
    })
    own: Object.assign({}, playing, {
        p: () => { const t = those(); if (t.length) acts.play(t[0]) },
        q: after(t => acts.toggleQueued(t)), "⇧Q": after(t => acts.queueUp(t, true)),
        e: after(t => acts.mark(t)),
        w: () => { for (const e of those()) acts.download(e); clearMarks() },
        m: () => win.menuAtPicked(), Menu: () => win.menuAtPicked(), "⇧F10": () => win.menuAtPicked(),
        "⇧J": () => win.moveRow(1), "⇧K": () => win.moveRow(-1)
    })
    navOwn: playing
    ownRepeats: ["←", "→", "⇧J", "⇧K"]
}
