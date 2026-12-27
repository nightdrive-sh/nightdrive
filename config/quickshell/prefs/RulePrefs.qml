import QtQuick
import Quickshell
import qs

// What the signal bus does on its own (docs/signals.md › Rules, #3761): the user's rules and Claude's in words, removing
// one, and the default notifications the catalogue gives (a plugin's "notify"), each on or muted. hypr/scripts/rules does
// the work (`list --json`, `remove`, `mute`, `unmute`): no second copy of its rules here.
Scope {
    id: r
    property var rules: []          // rules list --json's rules: the user's and Claude's
    property var defaults: []       // … its defaults, each with muted
    // … each once: a second rule by the same id only sends the signal the first one shows, and is muted with it
    readonly property var notices: defaults.filter((x, i) => defaults.findIndex(y => y.id === x.id) === i)
    property bool seen: false
    signal changing()               // something that shows is about to change
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/rules"

    function read() { reader.reread() }
    // Both show at once; read again once the last is written
    function remove(id) {
        changing()
        rules = rules.filter(x => x.id !== id)
        writer.write([script, "remove", id])
    }
    function mute(id, off) {
        changing()
        defaults = defaults.map(x => x.id === id ? Object.assign({}, x, { muted: off }) : x)
        writer.write([script, off ? "mute" : "unmute", id])
    }

    // The Hub's machine runs it, never this computer (docs/signals.md › On the Hub, #5735), or back here. could_hub: one that
    // could move, where the Hub has the service for it
    function setHub(id, on) {
        changing()
        rules = rules.map(x => x.id !== id ? x : Object.assign({}, x, on ? { hub: true, on_hub: {} } : { hub: false, on_hub: undefined, could_hub: {} }))
        writer.write([script, "hub", id, on ? "on" : "off"])
    }
    function hubOffered(x) { return !!(x.hub || x.could_hub) }
    // Why the Hub doesn't run it now, or what went wrong as it last did; "" when all is well
    function hubWrong(x) {
        const s = x.on_hub || x.could_hub || {}
        return s.missing || (s.error ? "Failed " + day(s.at) + ": " + s.error : "")
    }
    function hubSaid(x) {
        return hubWrong(x) || (x.on_hub && x.on_hub.at ? "Last ran " + day(x.on_hub.at)
            : x.hub ? "The Hub runs it instead of this computer, which can be off" : "Instead of this computer, which can then be off")
    }

    // ================= Words =================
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
        case "notify": return (a.phone ? "Notify your phone: " : "Notify: ") + a.title
        case "alarm": return "Alarm: " + a.text
        case "remind": return "Remind: " + a.text
        case "claude": return "Ask Claude" + (a.to ? " (" + a.to + ")" : "") + ": " + a.text
        case "run": return "Run: " + (a.argv || []).join(" ")
        case "hold": return "Hold: " + a.text
        case "tool": return "Tool " + a.tool
        }
        return a.type
    }
    function acts(x) { return (x["do"] || []).map(act).join(", ") }
    function when(x) {
        if (x.on !== "clock") return x.on + (x["for"] ? " for " + x["for"] + " s" : "")
        const days = x.days || []
        return "at " + x.at + (days.length && days.length < 7 ? " on " + days.join(", ") : "")
    }
    // A rule with a label is named by it, and its second line says when and what; one without is named by what it does
    // (its topic as the name would only repeat the line under it)
    function title(x) { return x.label || acts(x) }
    function line(x) {
        const parts = [when(x)].concat((x["if"] || []).map(c => "if " + cond(c)), (x["while"] || []).map(c => "while " + cond(c)))
        return parts.join(" · ") + (x.label ? "  →  " + acts(x) : "")
    }
    function flags(x) {
        return [x.by === "claude" ? "by Claude" : "", x.once ? "once" : "", x.instead ? "instead" : "",
                !x.hub ? "" : hubWrong(x) ? "on the Hub: not working" : "on the Hub",
                x.phone_missing ? "your phone gets none now" : "", x.login ? "at login too" : "", x.expires ? "until " + day(x.expires) : ""].filter(s => s).join(" · ")
    }
    function glyph(x) { return x.by === "claude" ? "bot" : "zap" }
    // A default notification by its title, or where that is filled in as it is sent ("{name} crashed"), by the start of
    // what the catalogue says of its signal
    function heading(x) {
        const title = (x["do"][0] || {}).title || ""
        return title !== "" && !title.includes("{") ? title : (x.label || "").split(/ ?[(:;]|\.( |$)/)[0].trim() || x.on
    }

    // No rules command (an install before the signal bus), or no answer: empty lists
    Sh {
        id: reader
        command: [r.script, "list", "--json"]
        onResult: text => {
            if (writer.busy) return             // between two changes: the read after the last one says it
            let j = {}
            try { j = JSON.parse(text) } catch (e) {}
            r.changing()
            r.rules = j.rules || []; r.defaults = j.defaults || []; r.seen = true
        }
    }
    // One at a time, in order, read back after the last: a quick second change isn't lost (#4755)
    Writes {
        id: writer
        name: "rules"
        onWritten: (job, text, code) => {
            if (code !== 0) r.failed(text.trim().split("\n").pop() || "rules failed")
            if (!busy) r.read()
        }
    }
}
