import QtQuick
import qs.kit

// Photos' keys: the shared ones from the kit's AppKeys, here what they do. The timeline goes in two directions, so h l ← →
// are its photos before and after, as in Files' grid; with a photo open the same keys turn the photos. The timeline has
// the keys in both, as the open photo is its picked one.
AppKeys {
    id: root
    required property var grid
    required property var viewer
    required property var side              // NavSidebar
    required property var acts              // PhotoActions
    required property var menu              // PhotoMenu
    signal viewPicked(string view)
    signal settingsAsked()
    signal quitAsked()
    signal fetchAsked()

    app: "photos"
    overPanel: ["reload"]                   // from the settings too, which say how it goes
    list: grid
    sidebar: side
    marking: grid.marks.keys
    rows: grid.photos
    index: grid.index
    onPicked: i => viewer.open ? viewer.to(i) : grid.pick(i)
    navCount: side.rows.length
    navIndex: side.index
    onNavPicked: i => viewPicked(side.rows[i].view)

    // The open photo covers the sidebar: its keys wait
    readonly property bool viewing: viewer.open
    takes: (t, e) => { if (viewing) viewer.wake(); return true }
    readonly property var covered: () => {}
    // What is done to photos is the same on the timeline and with one open (acts.targets())
    readonly property var changing: ({
        "delete": () => acts.remove(), copy: () => acts.copy(), undo: () => acts.undo(),
        "new": () => acts.askNewFolder(""), newFolder: () => acts.askNewFolder(""), reload: () => fetchAsked(), settings: () => settingsAsked(), quit: () => quitAsked()
    })
    does: Object.assign({}, changing, viewing ? ({
        move: d => viewer.go(d),
        open: (row, i, t) => { if (t === "⏎") viewer.close() },
        close: () => viewer.close(),
        back: covered, panes: covered, views: covered, stepView: covered, sidebar: covered, select: covered
    }) : ({
        move: d => grid.moveRow(d),
        open: () => { if (grid.index >= 0) viewer.show(grid.index) }
    }))
    navDoes: ({ quit: () => quitAsked() })

    own: viewing ? viewOwn : gridOwn
    navOwn: ({ Space: () => side.fold(side.index) ? undefined : pass, "⌘⇧⌫": () => acts.empty() })
    readonly property var ownBoth: ({
        m: () => acts.askMove(), u: () => acts.inTrash ? acts.restore(acts.targets()) : pass, "⌘⇧⌫": () => acts.empty(),
        Menu: () => menu.atPicked(), "⇧F10": () => menu.atPicked()
    })
    ownRepeats: ["h", "l", "+", "=", "-", "⌘+", "⌘=", "⌘-", "⌘⇧+"]
    readonly property var gridOwn: Object.assign({}, ownBoth, {
        // From the first photo on to the sidebar, as h does in a list
        h: () => grid.index > 0 ? grid.move(-1) : pass, "←": () => grid.index > 0 ? grid.move(-1) : pass,
        l: () => grid.move(1), "→": () => grid.move(1),
        Space: () => { if (grid.index >= 0) viewer.show(grid.index) },
        i: () => { if (grid.index >= 0) { viewer.show(grid.index); if (!viewer.info) viewer.infoToggled() } },
        PgDn: () => grid.page(1), PgUp: () => grid.page(-1)
    }, sizes(d => grid.zoom(d)))
    readonly property var viewOwn: Object.assign({}, ownBoth, {
        h: () => viewer.go(-1), "←": () => viewer.go(-1), PgUp: () => viewer.go(-1),
        l: () => viewer.go(1), "→": () => viewer.go(1), PgDn: () => viewer.go(1),
        Space: () => viewer.close(),
        i: () => viewer.infoToggled(),
        z: () => viewer.stage.toggle(),
        "⌘0": () => viewer.stage.zoomTo(1, undefined, undefined, true)
    }, sizes(d => viewer.stage.by(d > 0 ? 1.5 : 1 / 1.5)))
    // = is + without ⇧ on a US keyboard, and ⌘ with it says the ⇧
    function sizes(by) {
        const up = () => by(1), down = () => by(-1)
        return { "+": up, "=": up, "⌘+": up, "⌘=": up, "⌘⇧+": up, "-": down, "⌘-": down }
    }
}
