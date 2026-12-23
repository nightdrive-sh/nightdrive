import qs.prefs

// System: the update channel, and power (the launcher's BehaviourLevels, DisplayLevels › Battery and GameModeLevels). The
// computer's name, remote login and printers still open the launcher's levels
SettingsPage {
    id: page
    function read() { channel.read(); battery.read(); game.read() }
    ChannelPrefs { id: channel }
    BatteryPrefs { id: battery; active: page.active }
    GameModePrefs { id: game }

    readonly property var charge: battery.charge
    function channelName(id) { return (channel.channels.find(c => c[0] === id) || [])[1] || "" }

    controls: ({
        "update-channel": { kind: "choice", value: channel.channel, off: channel.channel === "",
            text: channel.channel === "custom" ? channel.branch || "Custom" : channelName(channel.channel),
            note: channel.channel === "custom" ? "On a branch of its own: choosing one switches to it" : undefined,
            options: channel.channels.map(c => ({ id: c[0], name: c[1], detail: c[0] === "stable" ? "Default" : "" })),
            ask: id => id === channel.channel ? null : { question: "Switch to " + channelName(id) + "?", action: "Switch and update", glyph: "git-branch",
                detail: "Nightdrive switches its branch and updates in a terminal." },
            pick: id => { if (id !== channel.channel) channel.use(id) } },

        "battery": { kind: "page", glyph: battery.glyph, note: battery.timeLeft || undefined,
            text: charge ? charge.percent + "% · " + battery.stateText : "",
            rows: battery.details.map(d => ({ id: d.label.toLowerCase(), kind: "info", name: d.label, glyph: d.icon, text: d.detail, danger: d.danger })) },
        "low-power-mode": { kind: "switch", on: battery.lowOn, set: on => battery.setLow(on), off: !battery.lowAvailable },
        "low-power-suggest": { kind: "switch", on: battery.suggest, set: on => battery.setSuggest(on), off: !battery.lowAvailable },
        "game-mode": { kind: "choice", value: game.mode, text: game.name + (game.onNow ? " · on now" : ""), off: !game.available || game.busy, pick: v => game.set(v),
            options: game.modes.map(m => ({ id: m[0], name: m[1], detail: m[0] === "playing" && !game.games ? "Needs Games" : "" })) }
    })
}
