import qs.prefs

// System: the computer's name, remote login, the update channel, the printers and power (the launcher's BehaviourLevels,
// PrintersLevels, DisplayLevels › Battery and GameModeLevels)
SettingsPage {
    id: page
    function read() { computer.read(); remote.read(); channel.read(); printers.read(); battery.read(); game.read() }
    ComputerName { id: computer }
    RemoteLogin { id: remote }
    ChannelPrefs { id: channel }
    PrinterPrefs { id: printers }
    BatteryPrefs { id: battery; active: page.active }
    GameModePrefs { id: game }
    XboxButtonPrefs { id: xbox }

    readonly property var charge: battery.charge
    function channelName(id) { return (channel.channels.find(c => c[0] === id) || [])[1] || "" }

    readonly property string asking: "Asking for your password…"
    readonly property var loginRows: [{ id: "on", name: "Remote login", glyph: "terminal", on: remote.state === "on", set: on => remote.set(on), off: remote.busy,
            note: remote.busy ? asking : remote.error || "Log in to this computer from another one with SSH" }]
        .concat(remote.state === "on" && remote.net.uuid ? [{ id: "network", name: "Allow from “" + remote.net.name + "”", glyph: "house",
            on: remote.net.allowed === "yes", set: on => remote.allow(on), off: remote.busy, note: "Safe at home or work, not on a café’s or hotel’s network" }] : [])
        .concat(remote.open ? [{ id: "open", kind: "info", name: "No firewalld here", glyph: "triangle-alert",
            note: "SSH is let in on every network, unless a firewall of your own stops it" }] : [])

    function printer(x) {
        return { id: "printer:" + x.name, comes: true, kind: "action", name: printers.label(x), glyph: printers.problem(x) ? "printer-x" : "printer", wraps: true,
                 section: printers.ssid ? "On " + printers.ssid : "On this network", note: printers.says(x).join(" · "), off: printers.busy !== "",
                 mark: x.default ? "check" : "", text: printers.busy === x.name ? "…" : x.default ? "Default" : "", run: () => printers.makeDefault(x.name) }
    }
    function job(j) {
        const going = printers.canceling.includes(j.id)
        return { id: "job:" + j.id, comes: true, kind: "item", name: printers.jobName(j), glyph: j.state === "printing" ? "printer" : "file-text", section: "Jobs", off: going,
                 note: printers.jobSays(j).join(" · "), text: going ? "Cancelling…" : j.pages ? j.pages + " p." : "",
                 remove: { question: "Cancel printing “" + printers.jobName(j) + "”?", action: "Cancel the job", glyph: "printer-x", run: () => printers.cancel(j.id) } }
    }
    function testPage(x) {
        const one = printers.printers.length === 1
        return { id: "test:" + x.name, comes: true, kind: "action", name: one ? "Print a test page" : "Print a test page on " + printers.label(x), glyph: "file-check", section: "Test page",
                 ask: { question: "Print a test page?", detail: "One page on " + printers.label(x) + ".", action: "Print", glyph: "printer" }, run: () => printers.testPage(x.name) }
    }
    readonly property var printerRows: (printers.message || printers.st.error ? [{ id: "error", kind: "info", name: "It didn’t go through", glyph: "circle-alert", wraps: true,
            note: printers.message || printers.st.error }] : [])
        .concat(printers.printers.length ? printers.printers.map(printer)
            : [{ id: "none", kind: "info", name: printers.looking ? "Looking for printers…" : "No printers on this network", glyph: "printer", wraps: true, note: printers.noneSaid }],
            printers.jobs.map(job), printers.printers.map(testPage))

    function xboxButton(key) { return { kind: "choice", value: xbox.value(key), text: xbox.name(key), options: xbox.options(key), pick: v => xbox.set(key, v) } }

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
        "printers": { kind: "page", text: printers.jobs.length ? printers.jobs.length + (printers.jobs.length > 1 ? " jobs" : " job") : printers.chosen ? printers.label(printers.chosen)
                : printers.seen && !printers.printers.length ? "None here" : "", rows: printerRows },

        "battery": { kind: "page", glyph: battery.glyph, note: battery.weak || battery.timeLeft || undefined,
            text: charge ? charge.percent + "% · " + battery.stateText : "",
            rows: battery.details.map(d => ({ id: d.label.toLowerCase(), kind: "info", name: d.label, glyph: d.icon, text: d.detail, danger: d.danger })) },
        "low-power-mode": { kind: "switch", on: battery.lowOn, set: on => battery.setLow(on), off: !battery.lowAvailable },
        "low-power-suggest": { kind: "switch", on: battery.suggest, set: on => battery.setSuggest(on), off: !battery.lowAvailable },
        "game-mode": { kind: "choice", value: game.mode, text: game.name + (game.onNow ? " · on now" : ""), off: !game.available || game.busy, pick: v => game.set(v),
            options: game.modes.map(m => ({ id: m[0], name: m[1], detail: m[0] === "playing" && !game.games ? "Needs Games" : "" })) },
        "xbox-button": xboxButton("xbox.guide"),
        "xbox-button-held": xboxButton("xbox.hold")
    })
}
