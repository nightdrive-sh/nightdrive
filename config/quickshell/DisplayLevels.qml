import QtQuick
import Quickshell
import "DisplayInfo.js" as Info
import "BatteryInfo.js" as Batt

// The launcher's Settings › Display (brightness, night light, Screen Mirroring's rows from MirroringLevels.qml, the
// Arrangement row that opens the Displays window (config/displays: where the screens are, the main one), the keyboard's backlight, and each output's scales and refresh rates) and Battery (charge and state, Low Power Mode, then the details, as in the top bar's battery menu).
// The brightness rows (screen, keyboard: the row's key) are sliders that Launcher.qml draws (bright, keys, setBright) and
// ←/→ steps (stepBright), also in the root search; Launcher.qml's displayItems() puts them there.
// Launcher.qml asks it like DefaultAppsLevels (levels, titles, parents, items, activate, footer, entered).
Item {
    id: p
    property var launcher: null

    property var displays: null               // [{ name, desc, scale, opts: [{ value, size }] }] (hypr/scripts/display list)
    property var rates: ({})                  // { output: { chosen: hz or "auto", hz: [...] } } (display rates)
    property real bright: -1                  // Brightness: 0..1 (hypr/scripts/brightness), -1 = no backlight (a VM) or not read yet
    property real pendingBright: -1           // the slider's value waiting to be applied (throttled)
    property real keys: -1                    // Keyboard backlight: 0..1, -1 = none (a desktop) or not read yet
    property real pendingKeys: -1
    property string night: ""                 // Night light: on | off (hypr/scripts/nightlight status)
    property var batt: null                   // Battery: { percent, state, timeText } (upower)
    property var battDetail: null             // and its details (topbar/scripts/sysinfo battery), null on a desktop
    property bool hasBattery: false           // the machine has its own battery: Settings lists Battery only then
    property var low: null                    // Low Power Mode (hypr/scripts/low-power status --json), null until read
    readonly property string brightness: Quickshell.env("HOME") + "/.config/hypr/scripts/brightness"   // reads, sets and steps on the eye's curve

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts"
    readonly property var levels: ["display", "otherdisplays", "battery"]
    readonly property var titles: ({ display: "Settings › Display", otherdisplays: "Settings › Other displays", battery: "Settings › Battery" })
    readonly property var parents: ({ display: "settings", otherdisplays: "settings", battery: "settings" })

    // Settings › Other displays: the screens beyond this computer's, by device, however they connect: AirPlay's
    // (Screen Mirroring, MirroringLevels.qml's mirrorRows, empty without doubletake) and a plugin's (displayRows: VNC
    // Display's iPads), as macOS's "Mirror or extend to". Display is this computer's own screens only.
    function others() {
        const l = launcher
        if (!l) return []
        return [...l.mirrorRows(), ...[].concat(...l.pluginExts.map(e => e.displayRows ? e.displayRows() : []))].filter(r => r.kind !== "header")
    }
    function hasOthers() { return launcher !== null && (launcher.mirrorRows().length > 0 || launcher.pluginExts.some(e => e.displayRows)) }
    // On Settings' row: what is in use now ("iPad, iPhone on"), else nothing
    function othersSummary() {
        const on = others().filter(r => r.active === true).map(r => r.name)
        return on.length > 0 ? on.join(", ") + " on" : undefined
    }

    // The brightness and night light rows' footers are Launcher.qml's: the root search has them too
    function footer(level, query) { return "" }
    // On every open: the root search has the brightness and night light rows too
    function opened() { brightProc.running = true; keysProc.running = true; nightProc.running = true }
    function entered(level) {
        if (level === "display") { displayProc.running = true; ratesProc.running = true; brightProc.running = true; keysProc.running = true; nightProc.running = true }
        if (level === "battery") { battProc.running = true; battDetailProc.running = true; lowProc.running = true }
    }
    function shiftActivate(it) {}

    function items(level, q) {
        const l = launcher
        if (level === "display") {
            // Brightness (slider rows for the screen and the keyboard, when they have a backlight, and night light), then Scale
            if (displays === null) return l.hint("Loading…")
            const desk = displays
            const out = bright < 0 ? [] : [{ kind: "brightness", key: "screen", name: "Screen", glyph: "sun", summary: Math.round(bright * 100) + "%" }]
            if (keys >= 0) out.push({ kind: "brightness", key: "keys", name: "Keyboard", glyph: "keyboard", summary: Math.round(keys * 100) + "%" })
            if (night !== "") out.push({ kind: "nightlight", name: "Night light", glyph: "moon", switchOn: night === "on" })
            if (out.length > 0) out.unshift({ kind: "header", name: "Brightness" })
            // Where the screens are and which is the main one: the Displays window, a picture to drag them in. Always
            // there, also with one screen on (a closed lid hid the laptop's old side rows, #1800), as a virtual screen or
            // a display plugged in later is placed there too
            out.push({ kind: "header", name: "Arrangement" },
                     { kind: "arrange", name: "Arrange displays", glyph: "move", summary: desk.length > 1 ? desk.length + " displays" : undefined,
                       footer: "Enter: open Displays  ·  drag the screens where they are on your desk" })
            // Scales the panel divides evenly, shown as the resulting desktop size ("looks like" in macOS); current one marked
            for (const d of desk) {
                out.push({ kind: "header", name: "Scale" + (desk.length > 1 ? " · " + d.name + (d.desc !== "-" ? "  " + d.desc : "") : "") })
                for (const o of d.opts) {
                    const cur = Math.abs(o.value - d.scale) < 0.01
                    out.push({ kind: "scale", output: d.name, value: o.value, name: o.size, glyph: cur ? "check" : "monitor",
                               summary: (cur ? "current · " : "") + "scale " + +o.value.toFixed(2) })
                }
                // Refresh rates at its resolution, only with a choice: Automatic is the display's preferred mode
                const r = rates[d.name]
                if (r && r.hz.length > 1) {
                    out.push({ kind: "header", name: "Refresh rate" + (desk.length > 1 ? " · " + d.name : "") })
                    for (const hz of r.hz) {
                        const cur = r.chosen !== "auto" && Math.abs(hz - r.chosen) < 0.01
                        out.push({ kind: "rate", output: d.name, value: String(hz), name: Math.round(hz) + " Hz", glyph: cur ? "check" : "monitor",
                                   summary: (cur ? "current · " : "") + +hz.toFixed(2) + " Hz" })
                    }
                    const auto = r.chosen === "auto"
                    out.push({ kind: "rate", output: d.name, value: "auto", name: "Automatic", glyph: auto ? "check" : "monitor",
                               summary: (auto ? "current · " : "") + "the display's preferred mode" })
                }
            }
            return out
        }
        if (level === "otherdisplays") {
            // Hints (still looking for AirPlay devices) last
            const o = others()
            if (o.length === 0) return l.hint("Screen Mirroring and VNC Display add them: Install › Plugins")
            return [...o.filter(r => r.kind !== "hint"), ...o.filter(r => r.kind === "hint")]
        }
        if (level === "battery") {
            // The same as the top bar's battery menu: charge and state, then the details
            if (batt === null) return l.hint(p.hasBattery ? "Loading…" : "No battery in this computer")
            const now = Batt.shownState(batt, battDetail), weak = Batt.weakCharger(battDetail)
            const rows = [{ kind: "stat", name: now.percent + "%  " + Batt.stateText(now.state),
                            glyph: weak ? "battery-warning" : now.state === "charging" ? "battery-charging" : batt.percent < 40 ? "battery-low" : batt.percent < 60 ? "battery-medium" : "battery-full",
                            summary: Batt.timeLeft(now) || undefined }]
            if (weak) rows.push({ kind: "note", name: weak })
            // Low Power Mode, and whether the 10 % warning offers it (without power-profiles-daemon: neither)
            if (low && low.available)
                rows.push({ kind: "lowpower", name: "Low Power Mode", glyph: "leaf", switchOn: low.state === "on",
                            footer: "Enter: on/off  ·  tuned's power-saver until the charger goes in" },
                          { kind: "lowsuggest", name: "Suggest at 10 %", glyph: "battery-warning", switchOn: low.suggest,
                            footer: "Enter: on/off  ·  the low battery warning offers Low Power Mode" })
            const details = Batt.details(battDetail)
            if (battDetail) rows.push({ kind: "header", name: "Details" })
            for (const d of details) rows.push({ kind: "stat", glyph: d.icon, name: d.label, summary: d.detail })
            return rows
        }
        return []
    }

    // The brightness and night light rows come from the root search too, so these work on any level
    function activate(it) {
        const l = launcher
        if (it.kind === "brightness") { l.shakeNow(); return true }   // ←/→ or the slider
        if (it.kind === "nightlight") {
            l.keepSelection()
            night = night === "on" ? "off" : "on"
            Quickshell.execDetached([scripts + "/nightlight", night])
            return true
        }
        if (it.kind === "lowpower" || it.kind === "lowsuggest") {   // Settings › Battery
            l.keepSelection()
            const on = it.kind === "lowpower" ? low.state !== "on" : !low.suggest
            low = Object.assign({}, low, it.kind === "lowpower" ? { state: on ? "on" : "off" } : { suggest: on })
            Quickshell.execDetached(it.kind === "lowpower" ? [scripts + "/low-power", on ? "on" : "off", "--by", "launcher"]
                                                           : [scripts + "/low-power", "suggest", on ? "on" : "off"])
            return true
        }
        if (it.kind === "arrange") {      // the Displays window comes next
            l.open = false
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/displays/displays"])
            return true
        }
        if (it.kind === "rate") {         // stays open like the scale rows; Hyprland reloads with the new mode
            l.keepSelection()
            rates = Info.withRate(rates, it.output, it.value)
            Quickshell.execDetached([scripts + "/display"].concat(Info.rateArgs(it.output, it.value)))
            return true
        }
        if (it.kind === "scale") {        // stays open like the theme rows; Hyprland reloads with the new scale
            l.keepSelection()
            displays = Info.withScale(displays, it.output, it.value)
            Quickshell.execDetached([scripts + "/display"].concat(Info.scaleArgs(it.output, it.value)))
            return true
        }
        return false
    }

    // keepSelection: the new percentage rebuilds the rows, which would move the selection to the top
    // key: "keys" = the keyboard's backlight, otherwise the screen's
    function setBright(v, key) {
        launcher.keepSelection()
        if (key === "keys") { keys = v; pendingKeys = v } else { bright = v; pendingBright = v }
        if (!brightApply.running) brightApply.start()
    }
    // ←/→: the brightness keys' own step (the script knows which percent really changes the panel), then the new value
    function stepBright(dir, key) {
        if (stepProc.running) return   // a held key: the next repeat takes it from the new value
        stepProc.key = key
        stepProc.command = [brightness, key === "keys" ? "kbd" : "screen", dir > 0 ? "up" : "down", "--quiet"]
        stepProc.running = true
    }
    Sh {
        id: stepProc
        property string key: ""
        onResult: text => {
            const j = text.match(/"brightness": (\d+)/)
            if (!j) return
            p.launcher.keepSelection()
            if (key === "keys") p.keys = parseInt(j[1]) / 100; else p.bright = parseInt(j[1]) / 100
        }
    }
    Timer {
        id: brightApply; interval: 60
        onTriggered: {
            if (p.pendingBright >= 0) Quickshell.execDetached([p.brightness, "screen", String(Math.round(p.pendingBright * 100)), "--quiet"])
            if (p.pendingKeys >= 0) Quickshell.execDetached([p.brightness, "kbd", String(Math.round(p.pendingKeys * 100)), "--quiet"])
            p.pendingBright = -1; p.pendingKeys = -1
        }
    }

    // Display: outputs and their even scales
    Sh {
        id: displayProc
        command: [p.scripts + "/display", "list"]
        onResult: text => {
            const first = p.displays === null
            p.displays = Info.list(text)
            if (first && p.launcher.level === "display" && p.launcher.query === "") p.launcher.selectFirst()   // was the Loading… hint
        }
    }
    Sh {
        id: ratesProc
        command: [p.scripts + "/display", "rates"]
        onResult: text => { p.launcher.keepSelection(); p.rates = Info.rates(text) }
    }
    // Brightness: read on entering and every 2 s while there (the brightness keys also work then),
    // not while the slider is held or a value is waiting to be applied
    Sh {
        id: brightProc
        // The script's percent is on the eye's curve; it fails without a backlight (a VM)
        command: [p.brightness, "screen"]
        onResult: text => {
            if (p.pendingBright >= 0) return
            const l = p.launcher
            const first = p.bright < 0
            const j = text.match(/"brightness": (\d+)/)
            const v = j ? parseInt(j[1]) / 100 : -1
            if (v !== p.bright && !first) l.keepSelection()   // changed elsewhere (the brightness keys)
            p.bright = v
            // The rows above the scales appear only now: select the first one (the brightness row)
            if (first && p.bright >= 0 && l.level === "display" && l.query === "") l.selectFirst()
        }
    }
    Sh {
        id: keysProc
        command: [p.brightness, "kbd"]
        onResult: text => {
            if (p.pendingKeys >= 0) return
            const j = text.match(/"brightness": (\d+)/)
            const v = j ? parseInt(j[1]) / 100 : -1
            if (v !== p.keys && p.keys >= 0) p.launcher.keepSelection()   // changed elsewhere (⌘F1/⌘F2)
            p.keys = v
        }
    }
    Timer { interval: 2000; repeat: true; running: p.launcher !== null && p.launcher.open && p.launcher.level === "display"; onTriggered: { brightProc.running = true; keysProc.running = true } }
    Sh {
        id: nightProc
        script: '"$HOME/.config/hypr/scripts/nightlight" status'
        onResult: text => { p.night = text.trim() }
    }
    // Battery: read on entering and every 5 s while there
    Sh {
        id: battProc
        script: Batt.SCRIPT
        onResult: text => {
            const v = Batt.parse(text)
            if (v.state === "") { p.batt = null; return }
            if (JSON.stringify(v) === JSON.stringify(p.batt)) return
            p.launcher.keepSelection()
            p.batt = v
        }
    }
    // Once at start: a desktop has none, and its Battery page would only say so
    Sh {
        running: true
        script: 'for d in "${NIGHTDRIVE_SYS_CLASS:-/sys/class}"/power_supply/*; do [ "$(cat "$d/type")" = Battery ] && [ "$(cat "$d/scope" 2>/dev/null)" != Device ] && { echo yes; break; }; done'
        onResult: text => { p.hasBattery = text.trim() === "yes" }
    }
    Sh {
        id: battDetailProc
        command: ["bash", "-c", "~/.config/topbar/scripts/sysinfo battery"]
        onResult: text => { try { p.battDetail = JSON.parse(text) } catch (e) { p.battDetail = null } }
    }
    Sh {
        id: lowProc
        script: '"$HOME/.config/hypr/scripts/low-power" status --json'
        onResult: text => { try { p.low = JSON.parse(text) } catch (e) { p.low = null } }
    }
    Timer { interval: 5000; repeat: true; running: p.launcher !== null && p.launcher.open && p.launcher.level === "battery"; onTriggered: { battProc.running = true; battDetailProc.running = true; lowProc.running = true } }
}
