import QtQuick
import qs.kit
import Quickshell
import Quickshell.Io

// A project's folder on this computer and its menu (the ⋯ by its name, or a right click on it in the sidebar). The menu
// is what one does to the project, short enough to need no search and the same for every one (#5140): Pin / Unpin
// (#3908), rename, icon and colour; how Claude works in it, a menu of its own in this one's place (ProjectClaude); archive (#3945) and
// delete last, apart from the rest. Split from shell.qml (#3932).
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: view
    required property var cli
    required property var toast
    required property var ask           // shell.qml's AppPrompt: the folder asked for
    required property var listEdits
    required property var projectLook
    // The project on show's: its folder, whether its tasks run in worktrees of their own (#3905), and whether its
    // runs land without asking, once the tests pass (#3921)
    property string folder: ""
    property bool worktree: false
    property bool landsItself: false
    property var menuList: null
    readonly property bool shown: menu.shown
    // Its Claude account changed: the PM pane and an open task's page show the account a new session starts on, read
    // until now only at their next read of the tasks (#4912)
    signal accountSet(string listId)

    function readFolder() {
        const view = app.view
        if (view.kind !== "list") { folder = ""; worktree = false; landsItself = false; return }
        cli.run(["folder", "--json", view.id], d => {
            folder = d ? d.folder : ""; worktree = !!(d && d.worktree); landsItself = !!(d && d.land === "auto")
        })
    }
    // The question starts from the project's own folder, read now: folder above is the project on show's, and the
    // menu, a run or the PM pane may ask for another (#3946). It is Files' Open window in its folder mode (`files pick
    // --folder`, #3901), the project's folder picked in the one above it so ⏎ keeps it; without Files (or when its
    // window doesn't come up) the typed question as before. A why (a run that waits for the folder) shows as a toast.
    function askFolder(listId, name, then, why) {
        // One folder window at a time: a second question said nothing, and what waited for it (a message, a run, a
        // Start) was dropped unseen (#4764). Its own callers keep what they can (the PM's message stays, to Retry)
        if (chooser.running || chooser.job) {
            toast.show("Files' folder window is open already" + (chooser.job ? ", for " + chooser.job.name : "")
                       + ": pick a folder there or close it first", { danger: true })
            return
        }
        // Taken at once, so a second question while the folder is read finds it too
        chooser.job = { listId: listId, name: name, then: then, why: why, now: "" }
        cli.run(["folder", "--json", listId], cur => {
            // A folder on another computer (HOST:PATH, #4203) isn't one Files can show: it starts from home then
            const now = cur && cur.folder && !cur.host ? cur.folder : ""
            if (why) toast.show(why)
            chooser.job = Object.assign({}, chooser.job, { now: now })
            // Files installed (its command on PATH), its picker from this checkout: the same version as Tasks, so a
            // Tasks newer than the Files on PATH (a Try) still has `pick`
            chooser.command = ["sh", "-c", 'command -v files >/dev/null || exit 127; exec "$0" pick --folder "$@"',
                               Quickshell.shellDir + "/../../files/bin/files", "--title", "Where does Claude work on " + name + "?", now || Quickshell.env("HOME") + "/"]
            chooser.running = true
        })
    }
    function askTyped(job) {
        ask.open("Where does Claude work on " + job.name + "?",
                 job.why || "A folder on this computer, e.g. ~/dotfiles. Each computer has its own; it isn't synced.",
                 job.now, path => setFolder(job.listId, path, job.then), "Save")
    }
    // HOST:PATH, an ssh name and the folder there (#4203): its runs work on that computer, mirrored here
    function askRemote(job) {
        ask.open("Where on another computer does Claude work on " + job.name + "?",
                 "HOST:PATH, as ssh and scp take it, e.g. server:~/Projects/app. The host needs Claude Code, "
                 + "python3 and a key ssh logs in with unasked.",
                 job.remote || "", path => setFolder(job.listId, path, job.then), "Save")
    }
    function setFolder(listId, path, then) {
        cli.run(["folder", "--json", listId, path], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            if (d.warning) toast.show(d.warning)
            readFolder()
            if (then) then()
        })
    }
    // files pick: the folder on stdout and exit 0; 1 is a cancel (nothing changes); anything else, no window
    Process {
        id: chooser
        property var job: null
        stdout: StdioCollector { id: chosen }
        onExited: code => {
            const j = job, path = chosen.text.trim().split("\n")[0]
            job = null
            if (!j) return
            if (code === 0 && path) root.setFolder(j.listId, path, j.then)
            else if (code !== 1) root.askTyped(j)
        }
    }
    function open(anchor, list) {
        menuList = list
        const place = menu.hold(anchor)     // the sidebar's rows may be made anew before the answer (#6122)
        // Its settings are this computer's, read now: Claude's row says where it works, so one without a folder shows it
        cli.run(["folder", "--json", list.id], d => {
            if (menuList !== list) return   // another project's menu was asked for meanwhile
            claude.begin(list, d)
            menu.open(place, rows())
        })
    }
    function rows() {
        const l = menuList, d = claude.now, items = []
        if (!l.archived)
            items.push(l.pinned > 0 ? { text: "Unpin", act: "unpin", glyph: "pin-off" } : { text: "Pin", act: "pin", glyph: "pin" })
        items.push({ text: "Rename…", act: "rename", glyph: "pencil" },
                   { text: "Icon and colour…", act: "look", glyph: "palette" })
        // Not read (the command failed): nothing to show of it, and the rest still works
        if (d) items.push({ text: "Claude in this project", act: "claude", glyph: "bot", line: true, opens: true, detail: where(d) })
        // Out of the sidebar, Today and Upcoming; the sidebar's Archived and ⌘K find it (#3945, #5910)
        items.push(l.archived ? { text: "Unarchive", act: "unarchive", glyph: "archive-restore", line: true }
                              : { text: "Archive", act: "archive", glyph: "archive", line: true },
                   { text: "Delete…", act: "delete", glyph: "trash" })
        return items
    }
    // The other computer's name, or the folder: its own name alone when the path would squeeze the row's words
    function where(d) {
        if (!d.folder) return "no folder"
        if (d.host) return d.host
        const path = claude.short(d.folder)
        return path.length <= 16 ? path : path.split("/").pop()
    }
    function back() { claude.level = ""; const r = rows(); menu.turn(r, r.findIndex(i => i.act === "claude")) }

    AppMenu {
        id: menu
        c: root.c
        gone: !!root.menuList && !root.app.lists.some(l => l.id === root.menuList.id)
        title: claude.level ? claude.title : root.menuList ? root.menuList.name : ""
        hint: claude.hint
        backable: claude.level !== ""
        // Short enough to read at a glance; only a long list of MCP servers is worth typing into
        search: claude.level === "mcp" && claude.servers > 8
        // Every row in sight, as Files' menu (#4516): the window's height, less the card's title, search, padding and
        // hint, and the room AppMenu adds for a heading
        maxRows: Math.max(6, Math.floor((root.app.height - 168) / rowHeight))
        onWentBack: claude.back()
        onPicked: item => {
            const l = root.menuList
            if (claude.level) claude.pick(item)
            else if (item.act === "claude") claude.show()
            else if (item.act === "rename") root.listEdits.rename(l)
            else if (item.act === "look") root.projectLook.open(l)
            else if (item.act === "pin" || item.act === "unpin") root.app.pinner.pin(l, item.act === "pin")
            else if (item.act === "archive" || item.act === "unarchive") root.app.pinner.archive(l, item.act === "archive")
            else if (item.act === "delete") root.listEdits.remove(l)
        }
    }
    ProjectClaude {
        id: claude
        menu: menu; cli: root.cli; toast: root.toast; ask: root.ask; folders: root
        onLeft: root.back()
        onAccountSet: listId => root.accountSet(listId)
    }
}
