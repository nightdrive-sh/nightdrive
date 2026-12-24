import QtQuick
import Quickshell
import qs.prefs

// The launcher's Settings › Claude writes (⌘⇧C, ClaudeWrite.qml): the model, whether it works in terminals, your own
// instructions, sent with every request, and apps of your own that it leaves out (Not in these apps: an open app is
// added with Enter, ⌘⌫ twice lets one back in; password managers and the like are always left out). Instructions are
// lines of claude/write.txt in the shared settings: type one and Enter adds it, an example is turned on with Enter, ⌘⌫
// twice turns one off; the file opens in the text editor too.
// prefs/ClaudeWritePrefs.qml reads and writes them all, for Settings' window too.
// The Claude menu's Claude writes settings… button opens this level.
Item {
    id: w
    property var launcher: null

    readonly property var inputs: ["claudewriteinstr"]   // text fields: ⌘⇧V pastes into them (ClipPicker)
    readonly property var levels: ["claudewrite", "claudewritemodel", "claudewriteinstr", "claudewriteapps"]
    readonly property var titles: ({ claudewrite: "Settings › Claude writes", claudewritemodel: "Claude writes › Model",
                                     claudewriteinstr: "Claude writes › Your instructions", claudewriteapps: "Claude writes › Not in these apps" })
    readonly property var parents: ({ claudewrite: "settings", claudewritemodel: "claudewrite", claudewriteinstr: "claudewrite",
                                      claudewriteapps: "claudewrite" })
    readonly property bool armsItself: true   // the rows' armKey is for ⌘⌫ (deleteSelected), not for Enter

    readonly property string model: p.model
    function modelName(id) { return p.modelName(id) }
    ClaudeWritePrefs { id: p; onFailed: why => Quickshell.execDetached(["notify-send", "-a", "Claude writes", "Couldn't change it", why]) }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "cwterm") return "Enter: on/off"
        if (cur.kind === "cwon") return "Cmd+Backspace: turn off"
        if (cur.kind === "cwex") return "Enter: use it"
        if (cur.kind === "cwadd") return "Enter: add"
        if (cur.kind === "cwblocked") return "Cmd+Backspace: let it back in"
        if (cur.kind === "cwapp") return "Enter: leave it out"
        if (level === "claudewriteinstr" && query === "") return "Type an instruction to add it"
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "settings" || levels.indexOf(level) >= 0) p.read()
        if (level === "claudewritemodel") Qt.callLater(() => launcher.selectWhere(r => r.value === w.model))
    }

    function items(level, q) {
        const l = launcher
        if (level === "claudewrite") {
            return [{ kind: "nav", name: "Model", glyph: "cpu", target: "claudewritemodel", summary: modelName(model) },
                    { kind: "nav", name: "Your instructions", glyph: "pen-line", target: "claudewriteinstr",
                      summary: p.inUse.replace("None", "none") },
                    { kind: "cwterm", name: "In terminals", glyph: "terminal", switchOn: p.terminals,
                      sub: "Select what you want done: the command goes on the command line, Enter runs it" },
                    { kind: "nav", name: "Not in these apps", glyph: "eye-off", target: "claudewriteapps",
                      summary: p.leftOut.replace("None", "none") },
                    { kind: "note", name: "Select text in any app and press ⌘⇧C: Claude writes it out" }]
        }
        if (level === "claudewritemodel") {
            return p.models.map(m => ({ kind: "cwmodel", value: m[0], name: m[1], sub: m[2], glyph: m[0] === model ? "check" : "cpu",
                                      summary: m[0] === model ? "current" : (m[0] === "sonnet" ? "default" : undefined) }))
        }
        if (level === "claudewriteinstr") {
            if (!p.loaded) return l.hint("Loading…")
            const rows = p.on.map(t => ({ kind: "cwon", name: t, glyph: "check", value: t, armKey: "cwoff:" + t, armHint: "⌘⌫ again to turn off" }))
            const ex = p.examples.map(t => ({ kind: "cwex", name: t, glyph: "plus", value: t }))
            const edit = { kind: "cwedit", name: "Open in text editor", glyph: "external-link" }
            const typed = l.query.trim()
            if (typed !== "") {
                // The file takes a # line as a comment, so claude-write refuses one (#4755): said here instead of an Add
                const add = typed.startsWith("#") ? [{ kind: "note", name: "An instruction can't start with #: the file reads such a line as a comment" }]
                          : p.on.indexOf(typed) < 0 ? [{ kind: "cwadd", name: "Add “" + typed + "”", glyph: "plus", value: typed }] : []
                return { all: add.concat(rows, ex).map(r => ({ item: r, text: r.kind === "cwadd" || r.kind === "note" ? typed : r.name })) }
            }
            return [{ kind: "header", name: "In use" }]
                .concat(rows.length ? rows : [{ kind: "note", name: "None yet: type one, or turn on an example" }],
                        ex.length ? [{ kind: "header", name: "Examples" }].concat(ex) : [], [{ kind: "header", name: "File" }, edit])
        }
        if (level === "claudewriteapps") {
            const rows = p.blocked.map(c => { const a = p.appOf(c)
                return { kind: "cwblocked", name: a.name, sub: c, iconFile: a.icon || undefined, glyph: a.icon ? undefined : "app-window",
                         value: c, armKey: "cwunblock:" + c, armHint: "⌘⌫ again to let it back in" } })
            const open = p.openApps().map(a => ({ kind: "cwapp", name: a.name, sub: a.id, iconFile: a.icon || undefined,
                                                glyph: a.icon ? undefined : "app-window", value: a.id }))
            const alwaysNote = { kind: "note", name: "Password managers and private windows are always left out" }
            if (l.query.trim() !== "") return { all: rows.concat(open).map(r => ({ item: r, text: r.name, extra: r.value })) }
            return [{ kind: "header", name: "Left out" }]
                .concat(rows.length ? rows : [{ kind: "note", name: "None of your own yet" }],
                        open.length ? [{ kind: "header", name: "Open apps" }].concat(open) : [], [alwaysNote])
        }
        return []
    }

    function activate(it) {
        const l = launcher
        if (it.kind === "cwterm") {
            l.keepSelection()
            p.setTerminals(!p.terminals)
            return true
        }
        if (it.kind === "cwmodel") {
            p.setModel(it.value)
            l.go("claudewrite")
            return true
        }
        if (it.kind === "cwadd" || it.kind === "cwex") {
            p.add(it.value)
            l.search("claudewriteinstr", "")
            Qt.callLater(() => l.selectWhere(r => r.kind === "cwon" && r.value === it.value))
            return true
        }
        if (it.kind === "cwon" || it.kind === "cwblocked") { l.shakeNow(); return true }   // ⌘⌫ does it: Enter does nothing by mistake
        if (it.kind === "cwapp") {
            p.block(it.value)
            l.search("claudewriteapps", "")
            Qt.callLater(() => l.selectWhere(r => r.kind === "cwblocked" && r.value === it.value))
            return true
        }
        if (it.kind === "cwedit") {
            l.open = false
            p.edit()
            return true
        }
        return false
    }
    // ⌘⌫ (IPC deleteSelected) or Delete with an empty search: a second press turns the selected instruction off, or lets
    // the selected app back in
    function deleteSelected() {
        const l = launcher
        if ((l.level !== "claudewriteinstr" && l.level !== "claudewriteapps") || l.query !== "") return false
        const it = l.results[l.selIndex]
        if (!it || (it.kind !== "cwon" && it.kind !== "cwblocked")) { l.shakeNow(); return true }
        if (l.armed !== it.armKey) { l.armed = it.armKey; disarmTimer.restart(); return true }
        l.armed = ""
        if (it.kind === "cwon") p.remove(it.value)
        else p.unblock(it.value)
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (w.launcher) w.launcher.armed = "" }
}
