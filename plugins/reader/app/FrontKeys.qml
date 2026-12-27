import QtQuick

// What the keys do on the front page and in the list (Front.qml), for ReaderKeys.qml. KeyHelp.qml has a line for each.
QtObject {
    required property var app        // the window
    required property var front      // Front
    required property bool held     // the key being done is a held one's repeat (AppKeys.held)
    readonly property var story: app.stories[front.current]

    // From the left edge of the first page, or the list, on to the sidebar; a held one stops there
    function goLeft(e) { if (!front.move("left") && !e.isAutoRepeat) app.toSide() }
    // In the list → l bring the keys to the story beside it (narrower, open it)
    function right() { if (front.listMode) front.enter(); else front.move("right") }

    readonly property var does: ({
        // A held one stops at the page's top or bottom: down a page is a few cards, and it would run through them all
        move: d => front.move(d > 0 ? "down" : "up", held),
        ends: last => last ? front.last() : front.first(),
        open: (row, i, t) => t === "o" ? app.openLink(story) : app.open(front.current),
        "delete": () => app.askRemove(app.source),
        rename: () => app.askRename(app.source),
        close: () => { if (app.fromFeeds) app.openFeeds() }
    })
    // The arrows and h j k l move the keyboard's story by where it is on the page, on to the next page at its edge
    // (#5400); PgUp PgDn and Space turn the page (in the list, a screenful)
    readonly property var own: ({
        "←": e => goLeft(e), h: e => goLeft(e), "→": () => right(), l: () => right(),
        PgDn: () => front.turn(1), Space: () => front.turn(1), PgUp: () => front.turn(-1), "⇧Space": () => front.turn(-1),
        s: () => app.toggleSaved(story), a: () => app.toggleLater(story),
        // As Calendar's ⇧D ⇧W pick its view
        "⇧F": () => app.setting("layout", "front"), "⇧L": () => app.setting("layout", "list")
    })
    readonly property var repeats: ["h", "l"]
}
