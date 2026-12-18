import QtQuick
import Quickshell
import Quickshell.Io

// Viewer's IPC (`qs ipc call viewer …`): open a file in its window (shell.qml), and the rest in the window meant, the
// last one active or given a file (app.cur()), as its api does it (ViewerWindow.qml). bin/viewer opens files here; the
// tests drive the window with the rest. The app is outside the handler: its properties would be offered over IPC.
Scope {
    id: root
    required property var app

    IpcHandler {
        target: "viewer"

        // The file in its window (its own, one showing nothing, or a new one): that window's title comes back
        function open(path: string): string { return root.app.open(path) }
        // The window meant now, its title: bin/viewer brings it forward
        function title(): string { return root.app.cur().title }
        // Every window, in the order they opened: [{ title, path, current }]
        function windows(): string {
            const c = root.app.cur()
            return JSON.stringify(root.app.windows.map(x => ({ title: x.title, path: x.path, current: x === c })))
        }
        // The window meant closed, as its title bar's × or ⌘W would (the last one quits); others: all but it (tests)
        function close(): void { const x = root.app.cur(); x.visible = false; root.app.closed(x) }
        function closeOthers(): void { const c = root.app.cur(); for (const x of root.app.windows.slice()) if (x !== c) { x.visible = false; root.app.closed(x) } }

        function goTo(page: int): void { root.app.cur().api.goTo(page) }
        // in, out, width, page, fit (⌘0), toggle (z), or a percentage
        function zoom(how: string): void { root.app.cur().api.zoom(how) }
        // The password prompt answered as typed and ⏎ ("" as Esc), for tests
        function password(pw: string): void { root.app.cur().api.password(pw) }
        // The search as typed in its field; find(1) and find(-1) as ⏎ and ⇧⏎
        function search(q: string): void { root.app.cur().api.search(q) }
        function find(d: int): void { root.app.cur().api.find(d) }
        function closeSearch(): void { root.app.cur().api.closeSearch() }
        // A drag with the mouse on page (from 1) from x1, y1 to x2, y2, in its points; the text selected comes back
        function select(page: int, x1: real, y1: real, x2: real, y2: real): string { return root.app.cur().api.select(page, x1, y1, x2, y2) }
        function selectPage(): string { return root.app.cur().api.selectPage() }
        function copy(): string { return root.app.cur().api.copy() }
        // A click on page at x, y (points): a link's page or address comes back in state (dry: none opens)
        function click(page: int, x: real, y: real, dry: bool): void { root.app.cur().api.click(page, x, y, dry) }
        // A right click there: its menu opens, its rows' names come back ("" when none opened)
        function menu(page: int, x: real, y: real): string { return root.app.cur().api.menu(page, x, y) }
        function closeMenu(): void { root.app.cur().api.closeMenu() }
        // ⌘P's panel; ⌘S with the file dialog's answer given (no dialog), "" for the dialog itself
        function printDoc(): void { root.app.cur().api.printDoc() }
        function closePrint(): void { root.app.cur().api.closePrint() }
        function saveAs(to: string): void { root.app.cur().api.saveAs(to) }
        // The sidebar: "on", "off" or "toggle" (⌘B); its list: "pages" or "contents"; an entry of the contents
        function sidebar(how: string): void { root.app.cur().api.sidebar(how) }
        function sidebarTab(tab: string): void { root.app.cur().api.sidebarTab(tab) }
        function contents(i: int): void { root.app.cur().api.contents(i) }
        function thumb(page: int): void { root.app.cur().api.thumb(page) }
        // Where it is, for tests and scripts: the page from 1, the zoom as a share, what went wrong, the window's title
        function state(): string { return root.app.cur().api.state() }
    }
}
