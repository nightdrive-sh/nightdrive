import QtQuick
import qs.kit

// Reader's keys: the shared ones from the kit's AppKeys (#5708), here what they do in the whole window and in the sidebar.
// What the page beside the sidebar does with them is the page's own: its does, own and repeats (FrontKeys.qml,
// ArticleView.qml, BookView.qml, PdfView.qml, Library.qml, FeedsPage.qml). KeyHelp.qml has a line for each.
AppKeys {
    id: root
    required property var win
    required property var page              // what shows beside the sidebar
    required property var feedsPage         // FeedsPage: the one page whose rows the kit moves in and marks

    app: "reader"
    list: feedsPage.list
    rows: win.feedsPage ? feedsPage.feeds : []
    index: feedsPage.current
    onPicked: i => feedsPage.pick(i)
    marks: win.feedsPage
    marking: feedsPage.marking

    // The sidebar's rows as it shows them: More among them, the feeds behind it not
    inSidebar: win.sideKeyed
    navCount: win.sideOrder.length
    navIndex: win.sideOrder.indexOf(win.feedsPage ? "more" : win.source)
    onNavPicked: i => win.pickBeside(i)

    // With the key sheet up a key does its own thing too, but for Esc: it was for the sheet
    sheetTakes: false
    property bool sheetWent: false
    Connections {
        target: root.sheet
        function onShownChanged() {
            if (root.sheet.shown) return
            root.sheetWent = true
            Qt.callLater(() => root.sheetWent = false)
        }
    }
    takes: (t, e) => !(t === "Esc" && sheetWent)
    overPanel: ["new", "paste", "reload", "settings", "sidebar"]
    asKeys: ["delete"]                      // ⌘⌫ asks from where d does, and from the story beside the list

    // Only ⌘V: v and p paste nothing here
    function paste(t) { if (t !== "") return pass; win.addFeed() }
    readonly property var both: ({
        "new": () => win.newFeed(),
        reload: () => win.refresh(),
        settings: () => win.feedsPage ? win.leaveFeeds() : win.openFeeds(),
        sidebar: () => win.sidebarChoice = !win.sidebarShown,
        quit: () => win.quit(true)
    })
    // From the page a row's number and Ctrl ↑ ↓ take the keys to the row's page
    does: Object.assign({
        panes: () => win.toSide(),
        back: () => win.toSide(),
        views: i => win.pickRow(win.sideOrder[i]),
        stepView: d => win.pickRow(win.sideOrder[navIndex + d]),
        paste: t => paste(t)
    }, both, page.does)
    own: page.own
    ownRepeats: page.repeats

    // In the sidebar they stay in it. On More the source below it isn't what shows
    navDoes: Object.assign({
        open: () => win.refocus(), panes: () => win.refocus(), close: () => win.refocus(),
        back: () => {},                     // nothing at its left
        rename: () => { if (!win.feedsPage) win.askRename(win.source) },
        "delete": () => { if (!win.feedsPage) win.askRemove(win.source) },
        paste: (i, t) => paste(t)
    }, both)
}
