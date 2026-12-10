import QtQuick
import qs.kit
import Quickshell
import Quickshell.Io
import "FileUrl.js" as FileUrl

// A project's folder on this computer and its menu (the ⋯ by its name, or a right click on it in the sidebar): rename,
// icon and colour, Pin / Unpin (#3908), a repo's build first (#4402), the folder Claude works in, worktrees (#3905), landing (#3921), its Claude account (#3895), its MCP servers (#3966), delete. Split from shell.qml (#3932).
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: view
    required property var cli
    required property var toast
    required property var ask           // shell.qml's AppPrompt: the folder asked for
    required property var listEdits
    required property var projectLook
    required property var builds        // Builds: the repos' builds this project's tasks land in (#4393)
    // The project on show's: its folder, whether its tasks run in worktrees of their own (#3905), and whether its
    // runs land without asking, once the tests pass (#3921)
    property string folder: ""
    property bool worktree: false
    property bool landsItself: false
    property var menuList: null
    property var accounts: []
    property string account: ""
    property Item menuAnchor: null
    readonly property bool shown: menu.shown
    // Its Claude account changed: the PM pane and an open task's page show the account a new session starts on, read
    // until now only at their next read of the tasks (#4912)
    signal accountSet(string listId)
    // Every row in sight, as Files' menu: at the kit's 9 rows a project with a build and worktrees ended evenly at "Land
    // button's word…", with Claude account and the rest scrolled out of sight and nothing to tell of them (#4516). The
    // window's height, less the card's title, search, padding and the room AppMenu adds for a heading
    readonly property int fitRows: Math.max(6, Math.floor((app.height - 124) / menu.rowHeight))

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
        menuAnchor = anchor
        // Its settings are this computer's, read now. A setting's row names the setting and shows its state as a
        // switch, with a line on what that means, not the action a click would take (#3946); each row its own icon.
        cli.run(["folder", "--json", list.id], d => {
            const on = !!(d && d.worktree)
            // A build's row first (#4402): it was a button in the head, which it took over (Jari); the dot on ⋯ says
            // when there is something new in it
            const items = root.builds.rows(list.id, root.c).concat([{ text: "Rename…", act: "rename", glyph: "pencil" },
                           { text: "Icon and colour…", act: "look", glyph: "palette" },
                           list.archived ? { text: "Unarchive", act: "unarchive", glyph: "archive-restore" }
                           : list.pinned > 0 ? { text: "Unpin", act: "unpin", glyph: "pin-off" } : { text: "Pin", act: "pin", glyph: "pin" },
                           { text: "Set folder for Claude…", act: "folder", glyph: "folder" },
                           { text: "Folder on another computer…", act: "remote", glyph: "server",
                             detail: d && d.host ? d.host : "" }])
            if (d && d.folder && !d.host)
                items.push({ text: "A worktree for each task", act: on ? "worktree-off" : "worktree-on", glyph: "git-branch",
                             checked: on, note: on ? "Each run on a branch of its own, until it lands"
                                                   : "Runs work in the folder itself" })
            // Land: yours (Try and Land wait in Needs you, #4066) or auto (lands once its tests pass), #3921
            if (on) {
                const auto = d.land === "auto"
                items.push({ text: "Land without asking", act: auto ? "land-ask" : "land-auto", glyph: "git-merge",
                             checked: auto, note: auto ? "A run lands by itself once its tests pass"
                                                       : "Land waits for you in Needs you" })
                // The Land button's word (#3991): the project's own, else made from its branch
                if (!auto)
                    items.push({ text: "Land button's word…", act: "land-word", glyph: "type",
                                 detail: d.land_word || root.defaultWord(d.base) })
            }
            // The account its new sessions start on, with more than one (synced by the Hub, as its icon)
            accounts = d && d.accounts ? d.accounts : []
            account = d ? d.account || "" : ""
            // Neither for a project on another computer: its runs are the host's Claude Code's, with its own (#4203)
            const here = !(d && d.host)
            if (accounts.length > 1 && here)
                items.push({ text: "Claude account…", act: "account", glyph: "user", detail: account || "not set" })
            // The MCP servers its sessions get (#3966): read when picked, as they come from its folder and account
            if (here) items.push({ text: "MCP servers…", act: "mcp", glyph: "plug" })
            // Out of the sidebar, Today and Upcoming; ⌘K finds it under Archived (#3945)
            if (!list.archived) items.push({ text: "Archive", act: "archive", glyph: "archive" })
            items.push({ text: "Delete…", act: "delete", glyph: "trash" })
            menu.open(anchor, items)
        })
    }
    function setWorktree(l, on) {
        cli.run(["folder", "--json", "--worktree", on ? "on" : "off", l.id], (d, err) => {
            if (err) { toast.show(err, { danger: true }); return }
            toast.show(on ? l.name + "'s tasks run in worktrees of their own" : l.name + "'s tasks run in its folder")
            readFolder()
        })
    }
    function setAccount(l, name) {
        cli.run(["folder", "--json", "--account", name, l.id], (d, err) => {
            if (err) { toast.show(err, { danger: true }); return }
            toast.show(name ? l.name + "'s new sessions run on the " + name + " account" : l.name + " has no account of its own")
            accountSet(l.id)
        })
    }
    // Each server a switch: a pick turns it the other way and opens the menu again on the same row, so several are
    // set in a row. "Claude Code's own" leaves the choice to Claude Code again (all but unapproved .mcp.json ones).
    function openMcp(l, at) {
        cli.run(["mcp", "--json", l.id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            const scope = { "claude.ai": "connectors (Gmail, Drive…)", user: "your account's", local: "this folder's",
                            project: "the project's .mcp.json", missing: "not found here" }
            const items = d.servers.map(s => ({ text: s.name, act: s.name, glyph: "server", checked: s.on,
                                                note: scope[s.scope] || s.scope }))
            if (!d.own)
                items.push({ text: "Claude Code's own choice", act: "", glyph: "rotate-ccw",
                             note: "Every server Claude Code would load" })
            mcpMenu.open(root.menuAnchor, items)
            if (at > 0) mcpMenu.current = Math.min(at, items.length - 1)
        })
    }
    function toggleMcp(l, item) {
        const at = mcpMenu.items.findIndex(i => i.act === item.act)
        const args = item.act ? ["mcp", "--json", item.checked ? "--off" : "--on", item.act, "--", l.id]
                              : ["mcp", "--json", "--reset", "--", l.id]
        cli.run(args, (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            toast.show(item.act ? l.name + "'s sessions " + (item.checked ? "leave out " : "get ") + item.act
                                : l.name + "'s sessions get what Claude Code loads")
            Qt.callLater(() => root.openMcp(l, at))
        })
    }
    // As landing.default_word makes it: the Land button's when the project has no word of its own
    function defaultWord(base) {
        return !base ? "Land" : base === "dev" ? "Vie deviin" : "Vie " + base + "-haaraan"
    }
    function askWord(l) {
        cli.run(["folder", "--json", l.id], d => {
            if (!d) return
            // ask.ask, not open(): an empty answer is one here, the word made from the branch again
            ask.okLabel = "Save"
            ask.ask("The Land button's word in " + l.name, d.land_word || "", text => root.setWord(l, text), -1,
                    "What Needs you's Land button says for landing in " + (d.base || "its branch") + ". Empty: "
                    + root.defaultWord(d.base) + ", made from the branch.")
        })
    }
    function setWord(l, text) {
        // "=": a word that starts with "-" is no option to argparse (#4768)
        cli.run(["folder", "--json", "--land-word=" + text, l.id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            toast.show(l.name + "'s Land button says “" + (d.land_word || root.defaultWord(d.base)) + "”")
        })
    }
    function setLand(l, auto) {
        cli.run(["folder", "--json", "--land", auto ? "auto" : "ask", l.id], (d, err) => {
            if (err) { toast.show(err, { danger: true }); return }
            toast.show(auto ? l.name + "'s runs land by themselves once their tests pass" : l.name + "'s runs ask before they land")
            readFolder()
        })
    }

    AppMenu {
        id: menu
        c: root.c
        title: root.menuList ? root.menuList.name : ""
        maxRows: root.fitRows
        onPicked: item => {
            const l = root.menuList
            if (item.act === "build") root.builds.start(item.build)
            else if (item.act === "build-log") Qt.openUrlExternally(FileUrl.fromPath(item.build.log))
            else if (item.act === "rename") root.listEdits.rename(l)
            else if (item.act === "look") root.projectLook.open(l)
            else if (item.act === "pin" || item.act === "unpin") root.app.pinner.pin(l, item.act === "pin")
            else if (item.act === "archive" || item.act === "unarchive") root.app.pinner.archive(l, item.act === "archive")
            else if (item.act === "delete") root.listEdits.remove(l)
            else if (item.act === "folder") root.askFolder(l.id, l.name, null)
            else if (item.act === "remote") Qt.callLater(() => root.cli.run(["folder", "--json", l.id], cur =>
                root.askRemote({ listId: l.id, name: l.name, then: null, remote: cur && cur.host ? cur.folder : "" })))
            else if (item.act === "worktree-on" || item.act === "worktree-off") root.setWorktree(l, item.act === "worktree-on")
            else if (item.act === "land-auto" || item.act === "land-ask") root.setLand(l, item.act === "land-auto")
            else if (item.act === "land-word") Qt.callLater(() => root.askWord(l))
            else if (item.act === "mcp") Qt.callLater(() => root.openMcp(l, 0))
            else if (item.act === "account")
                Qt.callLater(() => accountMenu.open(root.menuAnchor, root.accounts.map(n => ({ text: n, act: n, glyph: n === root.account ? "check" : "bot" }))
                    .concat([{ text: "None: the default account", act: "", glyph: root.account ? "circle" : "check" }])))
        }
    }
    AppMenu {
        id: accountMenu
        c: root.c
        title: root.menuList ? root.menuList.name + "'s Claude account" : ""
        hint: "New sessions start on it; Do task can pick another"
        onPicked: item => root.setAccount(root.menuList, item.act)
    }
    AppMenu {
        id: mcpMenu
        c: root.c
        title: root.menuList ? root.menuList.name + "'s MCP servers" : ""
        hint: "Its sessions get those on, from their next turn"
        maxRows: root.fitRows - 1       // the hint's line
        onPicked: item => root.toggleMcp(root.menuList, item)
    }
}
