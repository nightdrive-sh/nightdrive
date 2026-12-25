import QtQuick
import Quickshell
import qs.prefs

// The launcher's Tools › Rules (Dashboard #3761, phase 5 of #3747; docs/signals.md › Rules): what the signal bus does
// on its own. Alarms up come first: Enter acknowledges one (the card goes, the sound stops). Then your rules, each with
// what fires it, its conditions and actions on the second line and who made it: Enter twice (or ⌘⌫ twice) removes one,
// kept for `nightdrive rules restore`; Ctrl+Enter moves one the Hub can run there, or back. Last the default notifications the catalogue gives (a plugin's "notify"):
// Enter mutes one, again turns it back on. Typing filters the rows. The rules are prefs/RulePrefs.qml's, which
// Settings' Behaviour page uses too; hypr/scripts/alarm lists and acknowledges the alarms. Launcher.qml asks it like its other
// level files (levels, titles, parents, items, activate, footer, entered, deleteSelected, ctrlActivate).
Item {
    id: r
    property var launcher: null

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts/"
    readonly property alias rules: pref.rules
    readonly property alias defaults: pref.defaults
    RulePrefs {
        id: pref
        onChanging: if (r.launcher && r.launcher.level === "rules") r.launcher.keepSelection()
        onFailed: why => Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "Rules", "Couldn't change the rule", why])
    }
    property var alarms: []         // alarm list --json's alarms, oldest first

    readonly property var levels: ["rules"]
    readonly property var titles: ({ rules: "Tools › Rules" })
    readonly property var parents: ({ rules: "tools" })
    // Tools' row (LauncherMenus.qml), with how many alarms are up, else how many rules there are
    readonly property var toolRow: ({ kind: "nav", name: "Rules", glyph: "zap", target: "rules",
                                      summary: alarms.length ? alarms.length + (alarms.length > 1 ? " alarms" : " alarm")
                                             : rules.length ? String(rules.length) : undefined,
                                      extra: "signals automation when alarm acknowledge trigger automate sääntö hälytys" })

    function search(x) { return [x.on, x.label || "", pref.acts(x), x.by || ""].join(" ") }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "rulealarm") return "Enter: acknowledge"
        if (cur.kind === "rule") return "Enter twice or Cmd+Backspace twice: remove"
            + (cur.hubOffered ? " · Ctrl+Enter: " + (cur.hub ? "run on this computer" : "run on the Hub") : "")
        if (cur.kind === "ruledefault") return "Enter: " + (cur.muted ? "show it again" : "mute it")
        return "Ask Claude for a rule, or nightdrive rules add"
    }
    function opened() { refresh() }
    function entered(level) { if (level === "rules") refresh() }
    function shiftActivate(it) {}
    function refresh() { pref.read(); alarmProc.running = true }

    function items(level, q) {
        if (level !== "rules") return []
        const head = name => ({ item: { kind: "header", name: name }, text: "" })
        let all = []
        if (alarms.length) {
            all.push(head("Alarms"))
            all = all.concat(alarms.map(a => ({
                item: { kind: "rulealarm", id: a.id, name: a.title + (a.text ? ": " + a.text : ""), glyph: "siren",
                        summary: "since " + pref.day(a.at) + (a.rule ? " · rule " + a.rule : "") },
                text: a.title, extra: a.text || "" })))
            if (alarms.length > 1) all.push({ item: { kind: "rulealarm", id: "all", name: "Acknowledge all", glyph: "check-check" },
                                              text: "Acknowledge all", extra: "alarms" })
        }
        all.push(head("Rules"))
        if (!rules.length) all.push({ item: { kind: "note", name: "None yet: ask Claude (“when the download is done, tell me”)." }, text: "" })
        all = all.concat(rules.map(x => ({
            item: { kind: "rule", id: x.id, name: pref.title(x), sub: pref.line(x), summary: pref.flags(x) || undefined,
                    glyph: pref.glyph(x), armKey: "rule:" + x.id, hub: !!x.hub, hubOffered: pref.hubOffered(x) },
            text: pref.title(x), extra: search(x) })))
        if (defaults.length) {
            all.push(head("Default notifications"))
            all = all.concat(defaults.map(x => ({
                item: { kind: "ruledefault", id: x.id, muted: x.muted, name: x.on, sub: pref.acts(x),
                        glyph: x.muted ? "bell-off" : "bell", summary: x.muted ? "muted" : undefined, dimmed: x.muted },
                text: x.on, extra: "default notification " + pref.acts(x) })))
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
            pref.mute(it.id, !it.muted)
            return true
        }
        return false
    }
    function ctrlActivate(it) {
        if (it.kind !== "rule") return false
        if (it.hubOffered) pref.setHub(it.id, !it.hub)
        else launcher.shakeNow()
        return true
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
        pref.remove(it.id)
    }
    function arm(key) {
        if (launcher.armed !== key) { launcher.armed = key; disarmTimer.restart(); return false }
        launcher.armed = ""
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (r.launcher) r.launcher.armed = "" }

    Sh {
        id: alarmProc
        command: [r.scripts + "alarm", "list", "--json"]
        onResult: text => { try { r.alarms = JSON.parse(text).alarms || [] } catch (e) { r.alarms = [] } }
    }
    // One at a time, in order, read back after the last: a quick second change isn't lost (#4755)
    ShQueue { id: ackProc; onDone: if (!busy) alarmProc.reread() }
}
