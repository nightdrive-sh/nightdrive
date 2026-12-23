import qs.prefs

// Behaviour: notifications, the launcher and the mouse (the launcher's BehaviourLevels)
SettingsPage {
    id: page
    function read() {
        alerts.readSounds(); alerts.readAlerts()
        launcher.read()
        mouse.read()
    }
    AlertPrefs { id: alerts }
    NotifTime { id: time }
    LauncherPrefs { id: launcher }
    MousePrefs { id: mouse }

    function sounds(which) {
        return { kind: "choice", stay: true, value: alerts[which], pick: v => alerts.setSound(which, v),
                 options: alerts.choicesOf(which).map(s => ({ id: s[0], name: s[1], detail: s[0] === alerts.defaults[which] ? "Default" : "" })) }
    }
    function pref(key) { return { kind: "switch", on: launcher.values[key], set: on => launcher.set(key, on) } }
    function times(v) { return v + "×" }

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

        "scroll-speed": { kind: "choice", stay: true, value: mouse.scroll, text: mouse.scroll ? times(mouse.scroll) : "", pick: v => mouse.setScroll(v),
            options: mouse.scrolls.map(v => ({ id: v, name: times(v), detail: v === 1 ? "Default" : "" })) }
    })
}
