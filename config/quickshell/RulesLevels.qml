import QtQuick
import Quickshell

// The launcher's Tools › Rules (Dashboard #3761, phase 5 of #3747; docs/signals.md › Rules): what the signal bus does
// on its own. Alarms up come first: Enter acknowledges one (the card goes, the sound stops). Then your rules, each with
// what fires it, its conditions and actions on the second line and who made it: Enter twice (or ⌘⌫ twice) removes one,
// kept for `nightdrive rules restore`. Last the default notifications the catalogue gives (a plugin's "notify"):
// Enter mutes one, again turns it back on. Typing filters the rows. hypr/scripts/rules and alarm do the work
// (`list --json`, `remove`, `mute`, `ack`): no second copy of their rules here. Launcher.qml asks it like its other
// level files (levels, titles, parents, items, activate, footer, entered, deleteSelected).
Item {
    id: r
    property var launcher: null

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts/"
    property var rules: []          // rules list --json's rules: the user's and Claude's
    property var defaults: []       // … its defaults, each with muted
    property var alarms: []         // alarm list --json's alarms, oldest first

    readonly property var levels: ["rules"]
    readonly property var titles: ({ rules: "Tools › Rules" })
    readonly property var parents: ({ rules: "tools" })
    // Tools' row (LauncherMenus.qml), with how many alarms are up, else how many rules there are
    readonly property var toolRow: ({ kind: "nav", name: "Rules", glyph: "zap", target: "rules",
                                      summary: alarms.length ? alarms.length + (alarms.length > 1 ? " alarms" : " alarm")
                                             : rules.length ? String(rules.length) : undefined,
                                      extra: "signals automation when alarm acknowledge trigger automate sääntö hälytys" })

    function clock(s) { return Qt.formatTime(new Date(s * 1000), "HH:mm") }
    function day(s) {
        const d = new Date(s * 1000), now = new Date()
        return d.toDateString() === now.toDateString() ? clock(s) : Qt.formatDateTime(d, "ddd d.M. HH:mm")
    }
    function value(v) { return typeof v === "string" ? "“" + v + "”" : JSON.stringify(v) }
    readonly property var ops: ({ eq: "is", ne: "is not", contains: "contains", glob: "matches", "in": "is one of",
                                  lt: "<", le: "≤", gt: ">", ge: "≥" })
    function cond(c) {
        const where = c.topic ? c.topic + (c.key ? "@" + c.key : "") + " " : ""
        if (c.op === "exists") return where + c.field + (c.value === false ? " isn't there" : " is there")
        return where + c.field + " " + (ops[c.op] || c.op) + " " + value(c.value)
    }
    // An action in a few words, as rules_words.py says it on Claude's card, shorter
    function act(a) {
        switch (a.type) {
        case "notify": return "Notify: " + a.title
        case "alarm": return "Alarm: " + a.text
        case "remind": return "Remind: " + a.text
        case "claude": return "Ask Claude" + (a.to ? " (" + a.to + ")" : "") + ": " + a.text
        case "run": return "Run: " + (a.argv || []).join(" ")
        case "hold": return "Hold: " + a.text
        case "tool": return "Tool " + a.tool
        }
        return a.type
    }
    function when(x) {
        if (x.on !== "clock") return x.on + (x["for"] ? " for " + x["for"] + " s" : "")
        const days = x.days || []
        return "at " + x.at + (days.length && days.length < 7 ? " on " + days.join(", ") : "")
    }
    // A rule with a label is named by it, and its second line says when and what; one without is named by what it does
    // (its topic as the name would only repeat the line under it)
    function title(x) { return x.label || x["do"].map(act).join(", ") }
    function line(x) {
        const parts = [when(x)].concat((x["if"] || []).map(c => "if " + cond(c)), (x["while"] || []).map(c => "while " + cond(c)))
        return parts.join(" · ") + (x.label ? "  →  " + x["do"].map(act).join(", ") : "")
    }
    function flags(x) {
        return [x.by === "claude" ? "by Claude" : "", x.once ? "once" : "", x.instead ? "instead" : "",
                x.login ? "at login too" : "", x.expires ? "until " + day(x.expires) : ""].filter(s => s).join(" · ")
    }
    function search(x) { return [x.on, x.label || "", (x["do"] || []).map(act).join(" "), x.by || ""].join(" ") }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "rulealarm") return "Enter: acknowledge"
        if (cur.kind === "rule") return "Enter twice or Cmd+Backspace twice: remove"
        if (cur.kind === "ruledefault") return "Enter: " + (cur.muted ? "show it again" : "mute it")
        return "Ask Claude for a rule, or nightdrive rules add"
    }
    function opened() { refresh() }
    function entered(level) { if (level === "rules") refresh() }
    function shiftActivate(it) {}
    function refresh() { listProc.running = true; alarmProc.running = true }

    function items(level, q) {
        if (level !== "rules") return []
        const head = name => ({ item: { kind: "header", name: name }, text: "" })
        let all = []
        if (alarms.length) {
            all.push(head("Alarms"))
            all = all.concat(alarms.map(a => ({
                item: { kind: "rulealarm", id: a.id, name: a.title + (a.text ? ": " + a.text : ""), glyph: "siren",
                        summary: "since " + day(a.at) + (a.rule ? " · rule " + a.rule : "") },
                text: a.title, extra: a.text || "" })))
            if (alarms.length > 1) all.push({ item: { kind: "rulealarm", id: "all", name: "Acknowledge all", glyph: "check-check" },
                                              text: "Acknowledge all", extra: "alarms" })
        }
        all.push(head("Rules"))
        if (!rules.length) all.push({ item: { kind: "note", name: "None yet: ask Claude (“when the download is done, tell me”)." }, text: "" })
        all = all.concat(rules.map(x => ({
            item: { kind: "rule", id: x.id, name: title(x), sub: line(x), summary: flags(x) || undefined,
                    glyph: x.by === "claude" ? "bot" : "zap", armKey: "rule:" + x.id },
            text: title(x), extra: search(x) })))
        if (defaults.length) {
            all.push(head("Default notifications"))
            all = all.concat(defaults.map(x => ({
                item: { kind: "ruledefault", id: x.id, muted: x.muted, name: x.on, sub: x["do"].map(act).join(", "),
                        glyph: x.muted ? "bell-off" : "bell", summary: x.muted ? "muted" : undefined, dimmed: x.muted },
                text: x.on, extra: "default notification " + x["do"].map(act).join(" ") })))
        }
        return { all: all }
    }

    function activate(it) {
        if (it.kind === "rulealarm") {
            alarms = it.id === "all" ? [] : alarms.filter(a => a.id !== it.id)    // gone at once; read again after
            launcher.keepSelection()
            ackProc.run([scripts + "alarm", "ack", it.id])
            return true
        }
        if (it.kind === "rule") { remove(it); return true }
        if (it.kind === "ruledefault") {
            defaults = defaults.map(x => x.id === it.id ? Object.assign({}, x, { muted: !x.muted }) : x)
            launcher.keepSelection()
            doProc.run([scripts + "rules", it.muted ? "unmute" : "mute", it.id])
            return true
        }
        return false
    }
    // ⌘⌫ (IPC deleteSelected) or Delete on a rule with nothing typed: the same as Enter on it
    function deleteSelected() {
        const l = launcher
        if (l.level !== "rules" || l.query !== "") return false
        const it = l.results[l.selIndex]
        if (!it || it.kind !== "rule") { l.shakeNow(); return true }
        remove(it)
        return true
    }
    function remove(it) {
        if (!arm(it.armKey)) return
        rules = rules.filter(x => x.id !== it.id)
        launcher.keepSelection()
        doProc.run([scripts + "rules", "remove", it.id])
    }
    function arm(key) {
        if (launcher.armed !== key) { launcher.armed = key; disarmTimer.restart(); return false }
        launcher.armed = ""
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (r.launcher) r.launcher.armed = "" }

    // No rules command (an install before the signal bus): empty lists, the level still opens
    Sh {
        id: listProc
        command: [r.scripts + "rules", "list", "--json"]
        onResult: text => {
            try { const j = JSON.parse(text); r.rules = j.rules || []; r.defaults = j.defaults || [] }
            catch (e) { r.rules = []; r.defaults = [] }
        }
    }
    Sh {
        id: alarmProc
        command: [r.scripts + "alarm", "list", "--json"]
        onResult: text => { try { r.alarms = JSON.parse(text).alarms || [] } catch (e) { r.alarms = [] } }
    }
    // One at a time, in order, read back after the last: a quick second change isn't lost (#4755)
    ShQueue { id: ackProc; onDone: if (!busy) alarmProc.reread() }
    ShQueue { id: doProc; onDone: if (!busy) listProc.reread() }
}
