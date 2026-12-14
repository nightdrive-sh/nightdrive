import QtQuick
import Quickshell

// How Claude works in a project, the second menu of its menu (#5140; ProjectMenu, whose AppMenu shows these rows in its
// place): the folder, worktrees (#3905), landing (#3921) and the Land button's word (#3991), the Claude account (#3895)
// and the MCP servers (#3966). Set once and seldom touched, they were the long middle of the project's menu. A switch
// leaves the menu open, so several are set in a row, and each list leads back to the one it came from.
// A setting's row names the setting and shows its state, not the action a click would take (#3946).
QtObject {
    id: root
    required property var menu          // ProjectMenu's AppMenu
    required property var cli
    required property var toast
    required property var ask           // shell.qml's AppPrompt: the Land button's word
    required property var folders       // ProjectMenu: askFolder, askRemote, readFolder
    property var list: null             // { id, name }
    property var now: null              // `tasks folder --json`'s answer: how the project stands
    property string level: ""           // the list on show: claude, folder, account, mcp; "" the project's own menu
    property int servers: 0
    property int pending: 0             // switches on their way: only the last one's answer says how the project stands
    readonly property string title: level === "claude" ? "Claude in " + (list ? list.name : "")
        : level === "folder" ? "Where Claude works" : level === "account" ? "Claude account" : level === "mcp" ? "MCP servers" : ""
    readonly property string hint: level === "account" ? "New sessions start on it; Do task can pick another"
        : level === "mcp" ? "Its sessions get those on, from their next turn"
        : level === "claude" && now && now.host ? "Claude Code on " + now.host + " decides the rest" : ""
    signal left()                       // back to the project's own menu
    // Its Claude account changed: the PM pane and an open task's page show the account a new session starts on, read
    // until now only at their next read of the tasks (#4912)
    signal accountSet(string listId)

    function begin(l, d) { list = l; now = d; level = ""; pending = 0 }
    // The answer came for the menu still open at that list
    function here(l, at) { return menu.shown && list === l && level === at }
    function short(path) {
        const home = Quickshell.env("HOME")
        return path === home || path.startsWith(home + "/") ? "~" + path.slice(home.length) : path
    }
    // As landing.default_word makes it: the Land button's when the project has no word of its own
    function defaultWord(base) {
        return !base ? "Land" : base === "dev" ? "Vie deviin" : "Vie " + base + "-haaraan"
    }

    // act: the row the keys are on, the one just set or come back from
    function show(act) {
        level = "claude"
        const r = rows()
        menu.turn(r, r.findIndex(i => i.act === act))
    }
    function back() { if (level === "claude") left(); else show(level) }
    function rows() {
        const d = now
        const out = [{ text: "Folder", act: "folder", glyph: d.host ? "server" : "folder", opens: true,
                       detail: d.folder ? tail(short(d.folder)) : "not set" }]
        // Nothing more for a project on another computer: its runs are the host's Claude Code's, with its own account
        // and servers (#4203), and the host decides how they work (#4186)
        if (d.host) return out
        if (d.folder)
            out.push({ text: "A worktree for each task", act: "worktree", glyph: "git-branch", checked: d.worktree, stay: true,
                       note: d.worktree ? "Each run on a branch of its own, until it lands" : "Runs work in the folder itself" })
        // Land: yours (Try and Land wait in Needs you, #4066) or auto (lands once its tests pass), #3921
        if (d.worktree) {
            const auto = d.land === "auto"
            out.push({ text: "Land without asking", act: "land", glyph: "git-merge", checked: auto, stay: true,
                       note: auto ? "A run lands by itself once its tests pass" : "Land waits for you in Needs you" })
            // The Land button's word (#3991): the project's own, else made from its branch. No button, no word
            if (!auto) out.push({ text: "Land button's word…", act: "word", glyph: "type", detail: d.land_word || defaultWord(d.base) })
        }
        // The account its new sessions start on, with more than one (synced by the Hub, as its icon)
        if (d.accounts && d.accounts.length > 1)
            out.push({ text: "Claude account", act: "account", glyph: "user", opens: true, detail: d.account || "not set" })
        out.push({ text: "MCP servers", act: "mcp", glyph: "plug", opens: true })
        return out
    }
    // A long folder keeps its end, where its own name is
    function tail(path) { return path.length > 30 ? "…" + path.slice(-29) : path }

    function pick(item) {
        const l = list, d = now
        if (level === "claude") {
            if (item.act === "folder") showFolder()
            else if (item.act === "worktree") flip(["--worktree", d.worktree ? "off" : "on"], { worktree: !d.worktree })
            else if (item.act === "land") flip(["--land", d.land === "auto" ? "ask" : "auto"], { land: d.land === "auto" ? "ask" : "auto" })
            else if (item.act === "word") Qt.callLater(askWord)
            else if (item.act === "account") showAccounts()
            else if (item.act === "mcp") readMcp()
        }
        else if (level === "folder") {
            if (item.act === "here") folders.askFolder(l.id, l.name, null)
            else Qt.callLater(() => folders.askRemote({ listId: l.id, name: l.name, then: null, remote: d.host ? d.folder : "" }))
        }
        else if (level === "account") setAccount(item.act)
        else if (level === "mcp") toggleMcp(item)
    }
    // A switch turns at once, so another can be set right after it; the last one's answer is how the project stands
    function flip(args, change) {
        const l = list, asked = change.worktree === true
        now = Object.assign({}, now, change)
        menu.refresh(rows())
        pending++
        cli.run(["folder", "--json"].concat(args, [l.id]), (d, err) => {
            if (!d) toast.show(err, { danger: true })
            // Kept, but nothing to branch from there: the switch goes back off, and says why (folders.worktree_on)
            else if (asked && !d.worktree) toast.show(l.name + "'s folder isn't in a git repo with a commit: its tasks run in the folder itself")
            folders.readFolder()
            if (list !== l) return
            pending = Math.max(0, pending - 1)      // 0 already: the menu was opened again meanwhile
            if (pending) return
            if (d) stands(l, d)
            else cli.run(["folder", "--json", l.id], was => { if (was && list === l && !pending) stands(l, was) })
        })
    }
    function stands(l, d) { now = d; if (here(l, "claude")) menu.refresh(rows()) }
    function setAccount(name) {
        const l = list
        cli.run(["folder", "--json", "--account", name, l.id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            if (list === l) now = d
            if (here(l, "account")) show("account")
            accountSet(l.id)
        })
    }
    // One choice, this computer or another, each with its own question
    function showFolder() {
        level = "folder"
        menu.turn([{ text: "On this computer…", act: "here", glyph: "folder", detail: now.folder && !now.host ? "now" : "" },
                   { text: "On another computer…", act: "there", glyph: "server", detail: now.host ? "now" : "" }], now.host ? 1 : 0)
    }
    function showAccounts() {
        const names = now.accounts, own = now.account
        level = "account"
        menu.turn(names.map(n => ({ text: n, act: n, glyph: n === own ? "check" : "bot", stay: true }))
                       .concat([{ text: "None: the default account", act: "", glyph: own ? "circle" : "check", stay: true }]),
                  own ? names.indexOf(own) : names.length)
    }
    function askWord() {
        const l = list, d = now
        // ask.ask, not open(): an empty answer is one here, the word made from the branch again
        ask.okLabel = "Save"
        ask.ask("The Land button's word in " + l.name, d.land_word || "", text => setWord(l, text), -1,
                "What Needs you's Land button says for landing in " + (d.base || "its branch") + ". Empty: "
                + defaultWord(d.base) + ", made from the branch.")
    }
    function setWord(l, text) {
        // "=": a word that starts with "-" is no option to argparse (#4768)
        cli.run(["folder", "--json", "--land-word=" + text, l.id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            toast.show(l.name + "'s Land button says “" + (d.land_word || defaultWord(d.base)) + "”")
        })
    }

    // Read when picked, as they come from the project's folder and account. Each server a switch. "Claude Code's own"
    // leaves the choice to Claude Code again (all but unapproved .mcp.json ones).
    function readMcp() {
        const l = list, from = level
        cli.run(["mcp", "--json", l.id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            if (!here(l, from)) return
            servers = d.servers.length
            level = "mcp"
            menu.turn(mcpRows(d), 0)
        })
    }
    function mcpRows(d) {
        const scope = { "claude.ai": "connectors (Gmail, Drive…)", user: "your account's", local: "this folder's",
                        project: "the project's .mcp.json", missing: "not found here" }
        const items = d.servers.map(s => ({ text: s.name, act: s.name, glyph: "server", checked: s.on, stay: true,
                                            note: scope[s.scope] || s.scope }))
        if (!d.own)
            items.push({ text: "Claude Code's own choice", act: "", glyph: "rotate-ccw", line: true, stay: true,
                         note: "Every server Claude Code would load" })
        return items
    }
    function toggleMcp(item) {
        const l = list
        const args = item.act ? ["mcp", "--json", item.checked ? "--off" : "--on", item.act, "--", l.id]
                              : ["mcp", "--json", "--reset", "--", l.id]
        if (item.act) menu.refresh(menu.items.map(i => i.act === item.act ? Object.assign({}, i, { checked: !item.checked }) : i))
        pending++
        cli.run(args, (d, err) => {
            if (!d) toast.show(err, { danger: true })
            if (list !== l) return
            pending = Math.max(0, pending - 1)      // 0 already: the menu was opened again meanwhile
            if (pending) return
            if (d) { if (here(l, "mcp")) menu.refresh(mcpRows(d)) }
            else cli.run(["mcp", "--json", l.id], was => { if (was && here(l, "mcp") && !pending) menu.refresh(mcpRows(was)) })
        })
    }
}
