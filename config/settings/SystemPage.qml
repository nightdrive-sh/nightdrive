import qs.prefs

// System: the computer's name, remote login, the update channel, and power (the launcher's BehaviourLevels, DisplayLevels › Battery and GameModeLevels). Printers
// still open the launcher's level
SettingsPage {
    id: page
    function read() { computer.read(); remote.read(); channel.read(); battery.read(); game.read() }
    ComputerName { id: computer }
    RemoteLogin { id: remote }
    ChannelPrefs { id: channel }
    BatteryPrefs { id: battery; active: page.active }
    GameModePrefs { id: game }

    readonly property var charge: battery.charge
    function channelName(id) { return (channel.channels.find(c => c[0] === id) || [])[1] || "" }

    readonly property string asking: "Asking for your password…"
    readonly property var loginRows: [{ id: "on", name: "Remote login", glyph: "terminal", on: remote.state === "on", set: on => remote.set(on), off: remote.busy,
            note: remote.busy ? asking : remote.error || "Log in to this computer from another one with SSH" }]
        .concat(remote.state === "on" && remote.net.uuid ? [{ id: "network", name: "Allow from “" + remote.net.name + "”", glyph: "house",
            on: remote.net.allowed === "yes", set: on => remote.allow(on), off: remote.busy, note: "Safe at home or work, not on a café’s or hotel’s network" }] : [])
        .concat(remote.open ? [{ id: "open", kind: "info", name: "No firewalld here", glyph: "triangle-alert",
            note: "SSH is let in on every network, unless a firewall of your own stops it" }] : [])

    controls: ({
        "computer-name": { kind: "text", value: computer.name, off: computer.name === "" || computer.busy, save: v => computer.set(v), action: "Rename",
            note: computer.busy ? asking : computer.error || undefined, hint: "Phones and other computers see it. Renaming may ask for your password." },
        "remote-login": { kind: "page", text: remote.there ? (remote.state === "on" ? "On" : "Off") : "", rows: loginRows },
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
