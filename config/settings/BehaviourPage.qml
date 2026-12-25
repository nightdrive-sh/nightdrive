import qs.prefs

// Behaviour: notifications, the launcher and the mouse (the launcher's BehaviourLevels), and the signal bus's rules (Tools ›
// Rules there). An alarm that is up is something to act on, not a setting: the launcher's
SettingsPage {
    id: page
    function read() {
        alerts.readSounds(); alerts.readAlerts()
        launcher.read()
        mouse.read()
        rules.read()
    }
    AlertPrefs { id: alerts }
    NotifTime { id: time }
    LauncherPrefs { id: launcher }
    MousePrefs { id: mouse }
    RulePrefs { id: rules; onFailed: why => page.said(why, true) }

    function sounds(which) {
        return { kind: "choice", stay: true, value: alerts[which], pick: v => alerts.setSound(which, v),
                 options: alerts.choicesOf(which).map(s => ({ id: s[0], name: s[1], detail: s[0] === alerts.defaults[which] ? "Default" : "" })) }
    }
    function pref(key) { return { kind: "switch", on: launcher.values[key], set: on => launcher.set(key, on) } }
    function times(v) { return v + "×" }

    // A rule the Hub can run has a page of its own, where it is moved there and back; any other is only there to be removed
    function ruleRow(x) {
        const going = { question: "Remove “" + rules.title(x) + "”?", detail: "To get it back: nightdrive rules restore " + x.id, action: "Remove", run: () => rules.remove(x.id) }
        const row = { id: x.id, kind: "item", name: rules.title(x), note: rules.line(x), text: rules.flags(x), glyph: rules.glyph(x), wraps: true, remove: going }
        if (!rules.hubOffered(x)) return row
        return Object.assign(row, { kind: "page", rows: [
            { id: "hub", kind: "switch", name: "Run on the Hub", glyph: "folder-sync", note: rules.hubSaid(x), wraps: true, on: !!x.hub, off: !x.hub && rules.hubWrong(x) !== "",
              set: on => rules.setHub(x.id, on) },
            { id: "remove", kind: "action", name: "Remove", glyph: "trash-2", ask: going, run: going.run }] })
    }
    readonly property var ruleRows: rules.rules.map(ruleRow)
        .concat([{ id: "new", kind: "info", name: rules.rules.length ? "For a new one, ask Claude" : "None yet: ask Claude for one", glyph: "sparkles", wraps: true,
            note: "“When the download is done, tell me.” Or in a terminal: nightdrive rules add" }])
    readonly property var noticeRows: rules.notices.map(x => ({ id: x.id, name: rules.heading(x), note: x.on, glyph: x.muted ? "bell-off" : "bell", on: !x.muted, set: on => rules.mute(x.id, !on) }))
    readonly property int muted: rules.notices.filter(x => x.muted).length

    controls: ({
        "notification-time": { kind: "choice", value: time.seconds, text: time.seconds + " s", pick: v => time.set(v),
            options: time.choices.map(s => ({ id: s, name: s + " s", detail: s === time.defaultSeconds ? "Default" : "" })) },
        "internet-alerts": { kind: "switch", on: alerts.netWatch !== "off", set: on => alerts.setNetWatch(on) },
        "service-alerts": { kind: "switch", on: alerts.fumon === "on", set: on => alerts.setFumon(on) },

        "notification-volume": { kind: "choice", stay: true, value: alerts.level, text: alerts.level ? alerts.level + "%" : "", pick: v => alerts.setLevel(v),
            options: alerts.levels.map(v => ({ id: v, name: v + "%" })) },
        "regular-sound": sounds("regular"),
        "urgent-sound": sounds("urgent"),
        "system-sounds": { kind: "switch", on: alerts.system !== "off", set: on => alerts.setSystem(on) },
        "volume-key-sound": { kind: "switch", on: alerts.volume !== "off", set: on => alerts.setVolume(on),
            off: alerts.system === "off", note: alerts.system === "off" ? "Off with the system sounds" : undefined },

        "fuzzy-search": pref("fuzzy"),
        "shortcut-hints": pref("shortcuts"),
        "decimal-comma": pref("comma"),
        "launcher-music": pref("deck"),
        "launcher-contacts": pref("contacts"),
        "launcher-notes": pref("notes"),
        "launcher-calendar": pref("calendar"),
        "launcher-maps": pref("maps"),

        "scroll-speed": { kind: "choice", stay: true, value: mouse.scroll, text: mouse.scroll ? times(mouse.scroll) : "", pick: v => mouse.setScroll(v),
            options: mouse.scrolls.map(v => ({ id: v, name: times(v), detail: v === 1 ? "Default" : "" })) },

        "rules": { kind: "page", text: !rules.seen ? "" : rules.rules.length ? rules.rules.length + "" : "None", rows: ruleRows },
        "default-notifications": { kind: "page", text: !rules.seen ? "" : muted ? muted + " off" : "All on", off: rules.seen && !rules.notices.length, rows: noticeRows }
    })
}
