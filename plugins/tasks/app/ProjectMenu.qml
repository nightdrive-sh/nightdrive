import QtQuick
import qs.kit

// A project's folder on this computer and its menu (the ⋯ by its name, or a right click on it in the sidebar): rename,
// icon and colour, Pin / Unpin (#3908), the folder Claude works in, worktrees (#3905), landing (#3921), its Claude account (#3895), delete. Split from shell.qml (#3932).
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
    property var accounts: []
    property string account: ""
    property Item menuAnchor: null
    readonly property bool shown: menu.shown

    function readFolder() {
        const view = app.view
        if (view.kind !== "list") { folder = ""; worktree = false; landsItself = false; return }
        cli.run(["folder", "--json", view.id], d => {
            folder = d ? d.folder : ""; worktree = !!(d && d.worktree); landsItself = !!(d && d.land === "auto")
        })
    }
    function askFolder(listId, name, then, why) {
        ask.open("Where does Claude work on " + name + "?",
                 why || "A folder on this computer, e.g. ~/dotfiles. Each computer has its own; it isn't synced.",
                 folder, path => cli.run(["folder", "--json", listId, path], (d, err) => {
                     if (!d) { toast.show(err, { danger: true }); return }
                     readFolder()
                     if (then) then()
                 }))
    }
    function open(anchor, list) {
        menuList = list
        menuAnchor = anchor
        // Whether its tasks get worktrees is this computer's, read now: the menu says which way it switches it
        cli.run(["folder", "--json", list.id], d => {
            const on = !!(d && d.worktree)
            const items = [{ text: "Rename…", act: "rename" },
                           { text: "Icon and colour…", act: "look" },
                           list.pinned > 0 ? { text: "Unpin", act: "unpin" } : { text: "Pin", act: "pin" },
                           { text: "Set folder for Claude…", act: "folder" }]
            if (d && d.folder)
                items.push({ text: on ? "Work in the folder itself" : "A worktree for each task", act: on ? "worktree-off" : "worktree-on" })
            // Land: ask (one question in the run's thread) or auto (lands once its tests pass), #3921
            if (on)
                items.push(d.land === "auto" ? { text: "Ask before landing", act: "land-ask" }
                                             : { text: "Land without asking", act: "land-auto" })
            // The account its new sessions start on, with more than one (synced by the Hub, as its icon)
            accounts = d && d.accounts ? d.accounts : []
            account = d ? d.account || "" : ""
            if (accounts.length > 1)
                items.push({ text: "Claude account…", act: "account", detail: account || "not set" })
            items.push({ text: "Delete…", act: "delete" })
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
        onPicked: item => {
            const l = root.menuList
            if (item.act === "rename") root.listEdits.rename(l)
            else if (item.act === "look") root.projectLook.open(l)
            else if (item.act === "pin" || item.act === "unpin") root.app.pinner.pin(l, item.act === "pin")
            else if (item.act === "delete") root.listEdits.remove(l)
            else if (item.act === "folder") root.askFolder(l.id, l.name, null)
            else if (item.act === "worktree-on" || item.act === "worktree-off") root.setWorktree(l, item.act === "worktree-on")
            else if (item.act === "land-auto" || item.act === "land-ask") root.setLand(l, item.act === "land-auto")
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
}
