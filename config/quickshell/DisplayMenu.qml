import QtQuick
import Quickshell
import "DisplayInfo.js" as Info

// Display: screen brightness (brightnessctl), night light (hypr/scripts/nightlight), Screen Mirroring over AirPlay
// (the mirroring plugin: plugins/mirroring, bin/mirroring; hidden without it or while it's off) and the scale of each output (hypr/scripts/display: only scales the
// panel divides evenly, shown as the resulting desktop size) and its refresh rate.
// The launcher's Settings › Display has the same settings.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 10

    property real screen: -1         // -1 = no display backlight (a VM)
    property real pending: -1
    property string night: ""        // on | off
    property var displays: []        // [{ name, desc, scale, opts: [{ value, size }] }]
    property var rates: ({})         // { output: { chosen: hz or "auto", hz: [...] } } (display rates)
    property bool mirrorAvail: false
    property var mirrorDevices: []   // [{ name, model, ip }] (doubletake-ctl devices)
    property string mirrorState: "idle"   // idle | connecting | pin_required | streaming
    property string mirrorIp: ""
    readonly property string brightness: Quickshell.env("HOME") + "/.config/hypr/scripts/brightness"   // reads and sets the percent on the eye's curve
    readonly property string displayScript: Quickshell.env("HOME") + "/.config/hypr/scripts/display"
    readonly property string mirrorScript: Quickshell.env("HOME") + "/.local/bin/mirroring"
    signal close()

    function refresh() { briProc.running = true; nightProc.running = true; mirrorProc.running = true }
    Component.onCompleted: { refresh(); displayProc.running = true; ratesProc.running = true }
    Timer { interval: 3000; repeat: true; running: true; onTriggered: m.refresh() }

    Timer {
        id: apply; interval: 60
        onTriggered: {
            if (m.pending < 0) return
            Quickshell.execDetached([m.brightness, "screen", String(Math.round(m.pending * 100)), "--quiet"])
            m.pending = -1
        }
    }
    Sh {
        id: briProc
        // The script's percent is on the eye's curve (it alone converts); it fails without a backlight (a VM)
        command: [m.brightness, "screen"]
        onResult: text => {
            if (brightRow.pressed || m.pending >= 0) return
            const j = text.match(/"brightness": (\d+)/)
            m.screen = j ? parseInt(j[1]) / 100 : -1
        }
    }
    Sh {
        id: nightProc
        script: '"$HOME/.config/hypr/scripts/nightlight" status'
        onResult: text => { m.night = text.trim() }
    }
    Sh {
        id: mirrorProc
        script: 'c="$HOME/.local/bin/doubletake-ctl"; [ -x "$c" ] || exit 0; "$c" status; echo; "$c" devices'
        onResult: text => {
            const parts = text.trim().split(/\n(?=\{)/)   // two JSON objects: status, then devices
            let st = null, dev = null
            try { st = JSON.parse(parts[0]); dev = JSON.parse(parts[1]) } catch (e) {}
            m.mirrorAvail = Plugins.has("mirroring") && st !== null && st.ok === true   // off: hidden, though doubletake runs
            m.mirrorState = st && st.state ? st.state : "idle"
            m.mirrorIp = st && st.device_ip ? st.device_ip : ""
            const devices = dev && dev.devices ? dev.devices.map(d => ({ name: d.name, model: d.model || "", ip: d.ip })) : []
            if (JSON.stringify(devices) !== JSON.stringify(m.mirrorDevices)) m.mirrorDevices = devices   // every 3 s: the same rows stay
        }
    }
    Sh {
        id: displayProc
        command: [m.displayScript, "list"]
        onResult: text => m.displays = Info.list(text)
    }
    Sh {
        id: ratesProc
        command: [m.displayScript, "rates"]
        onResult: text => m.rates = Info.rates(text)
    }

    MenuHeader { width: parent.width; title: "Display" }

    MenuSection { visible: m.screen >= 0; title: "Brightness" }
    MenuSliderRow {
        id: brightRow
        visible: m.screen >= 0
        icon: "sun"
        value: Math.max(0, m.screen)
        onMoved: v => { m.screen = v; m.pending = v; if (!apply.running) apply.start() }
    }
    MenuSwitchRow {
        visible: m.night !== ""
        icon: "moon"
        label: "Night light"
        checked: m.night === "on"
        onToggled: {
            m.night = checked ? "off" : "on"
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/nightlight", m.night])
        }
    }

    MenuSection { visible: m.mirrorAvail; apart: true; title: "Screen Mirroring" }
    MenuNote {
        visible: m.mirrorAvail && m.mirrorDevices.length === 0
        text: "Looking for AirPlay devices…"
    }
    Column {
        visible: m.mirrorAvail
        width: parent.width
        spacing: 2
        Repeater {
            model: m.mirrorAvail ? m.mirrorDevices : []
            delegate: MenuRow {
                required property var modelData
                readonly property bool mine: modelData.ip === m.mirrorIp && m.mirrorState !== "idle"
                width: parent.width
                icon: /STR-|receiver|HomePod|AudioAccessory|speaker/i.test(modelData.name + " " + modelData.model) ? "speaker" : "tv"
                label: modelData.name
                active: mine && m.mirrorState === "streaming"
                checkIcon: mine && m.mirrorState === "streaming" ? "check" : ""
                hoverCheckIcon: mine ? "x" : ""   // a click stops mirroring
                busy: mine && m.mirrorState !== "streaming"
                detail: "AirPlay"   // the only kind for now (doubletake); Google Cast goes through Chromium
                onClicked: {
                    if (mine) { m.mirrorState = "idle"; Quickshell.execDetached([m.mirrorScript, "stop"]); return }
                    // The share window comes next (and the launcher for a receiver's code): the menu gets out of the way
                    Quickshell.execDetached([m.mirrorScript, "connect", modelData.ip])
                    m.close()
                }
            }
        }
    }

    // Each display's scales under its own name (the laptop's screen, the external one's model), "scale" on the right
    Repeater {
        model: m.displays
        delegate: Column {
            required property var modelData
            readonly property var d: modelData
            width: m.width
            spacing: 2
            readonly property bool laptop: /^eDP-/.test(d.name)   // a laptop's panel (BUILTIN_DISPLAY in hyprland.lua)
            MenuSection {
                apart: true
                title: m.displays.length < 2 ? "Scale" : laptop ? "Laptop screen" : (d.desc !== "-" ? d.desc.replace(/\s+0x[0-9A-Fa-f]+$/, "") : d.name)
                subtitle: m.displays.length < 2 ? "" : "Scale"
            }
            Repeater {
                model: d.opts
                delegate: MenuRow {
                    required property var modelData
                    readonly property bool cur: Math.abs(modelData.value - d.scale) < 0.01
                    width: parent.width
                    icon: laptop ? "laptop" : "monitor"
                    label: modelData.size
                    detail: "scale " + +modelData.value.toFixed(2)
                    active: cur
                    checkIcon: cur ? "check" : ""
                    onClicked: {
                        if (cur) return
                        // Copied first: the new m.displays rebuilds this delegate, and d and modelData go with it
                        const name = d.name, value = modelData.value
                        Quickshell.execDetached([m.displayScript].concat(Info.scaleArgs(name, value)))
                        // Shown as chosen at once; Hyprland reloads with the new scale and the menu follows
                        m.displays = Info.withScale(m.displays, name, value)
                    }
                }
            }
            // Its refresh rates, only with a choice: Automatic is the display's preferred mode (a TV's is often 60 Hz)
            readonly property var r: m.rates[d.name] || null
            readonly property var rateRows: r && r.hz.length > 1
                ? r.hz.map(hz => ({ value: String(hz), label: Math.round(hz) + " Hz", detail: +hz.toFixed(2) + " Hz",
                                    cur: r.chosen !== "auto" && Math.abs(hz - r.chosen) < 0.01 }))
                      .concat([{ value: "auto", label: "Automatic", detail: "preferred mode", cur: r.chosen === "auto" }])
                : []
            // Apart, as the Scale title: it follows a list of rows (#5236). This Column's spacing is 2 where the menu's
            // is 10, so the 8 more keeps the room above it the same as above Scale.
            MenuSection { visible: rateRows.length > 0; apart: true; topPadding: 28; title: "Refresh rate" }
            Repeater {
                model: rateRows
                delegate: MenuRow {
                    required property var modelData
                    width: parent.width
                    icon: laptop ? "laptop" : "monitor"
                    label: modelData.label
                    detail: modelData.detail
                    active: modelData.cur
                    checkIcon: modelData.cur ? "check" : ""
                    onClicked: {
                        if (modelData.cur) return
                        const name = d.name, value = modelData.value
                        Quickshell.execDetached([m.displayScript].concat(Info.rateArgs(name, value)))
                        m.rates = Info.withRate(m.rates, name, value)
                    }
                }
            }
        }
    }
}
