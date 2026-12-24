import QtQuick
import Quickshell
import "DisplayInfo.js" as Info
import qs.prefs

// The launcher's Settings › Display (brightness, night light, Screen Mirroring's rows from MirroringLevels.qml, the
// Arrangement row that opens Settings' Arrange displays (config/settings/displays: where the screens are, the main one), the keyboard's backlight, and each output's scales and refresh rates) and Battery (charge and state, Low Power Mode, then the details, as in the top bar's battery menu).
// The brightness rows (screen, keyboard: the row's key) are sliders that LauncherRow.qml draws (bright, keys, setBright) and
// ←/→ steps (stepBright), also in the root search; Launcher.qml's displayItems() puts them there.
// Launcher.qml asks it like DefaultAppsLevels (levels, titles, parents, items, activate, footer, entered).
Item {
    id: p
    property var launcher: null

    property var displays: null               // [{ name, desc, scale, opts: [{ value, size }] }] (hypr/scripts/display list)
    property var rates: ({})                  // { output: { chosen: hz or "auto", hz: [...] } } (display rates)
    property bool hasBattery: false           // the machine has its own battery: Settings lists Battery only then
    // The brightnesses with night light, and the battery with Low Power Mode: prefs/, which Settings' pages use too.
    // keepSelection: a new percentage rebuilds the rows, which would move the selection to the top
    Brightness {
        id: light
        active: p.launcher !== null && p.launcher.open && p.launcher.level === "display"
        onChanging: p.launcher.keepSelection()
        // The rows above the scales appear only now: select the first one (the brightness row)
        onFound: if (p.launcher.level === "display" && p.launcher.query === "") p.launcher.selectFirst()
    }
    BatteryPrefs {
        id: battery
        active: p.launcher !== null && p.launcher.open && p.launcher.level === "battery"
        onChanging: p.launcher.keepSelection()
    }
    readonly property alias bright: light.screen       // 0..1, -1 = no backlight (LauncherRow's sliders)
    readonly property alias keys: light.keys
    function setBright(v, key) { light.set(v, key) }
    function stepBright(dir, key) { light.step(dir, key) }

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
    function opened() { light.read() }
    function entered(level) {
        if (level === "display") { displayProc.running = true; ratesProc.running = true; light.read() }
        if (level === "battery") battery.read()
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
            if (light.night !== "") out.push({ kind: "nightlight", name: "Night light", glyph: "moon", switchOn: light.night === "on" })
            if (out.length > 0) out.unshift({ kind: "header", name: "Brightness" })
            // Where the screens are and which is the main one: Settings' Arrange displays, a picture to drag them in. Always
            // there, also with one screen on (a closed lid hid the laptop's old side rows, #1800), as a virtual screen or
            // a display plugged in later is placed there too
            out.push({ kind: "header", name: "Arrangement" },
                     { kind: "arrange", name: "Arrange displays", glyph: "move", summary: desk.length > 1 ? desk.length + " displays" : undefined,
                       footer: "Enter: open Settings  ·  drag the screens where they are on your desk" })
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
            const c = battery.charge
            if (c === null) return l.hint(p.hasBattery ? "Loading…" : "No battery in this computer")
            const rows = [{ kind: "stat", name: c.percent + "%  " + battery.stateText, glyph: battery.glyph, summary: battery.timeLeft || undefined }]
            if (battery.weak) rows.push({ kind: "note", name: battery.weak })
            // Low Power Mode, and whether the 10 % warning offers it (without power-profiles-daemon: neither)
            if (battery.lowAvailable)
                rows.push({ kind: "lowpower", name: "Low Power Mode", glyph: "leaf", switchOn: battery.lowOn,
                            footer: "Enter: on/off  ·  tuned's power-saver until the charger goes in" },
                          { kind: "lowsuggest", name: "Suggest at 10 %", glyph: "battery-warning", switchOn: battery.suggest,
                            footer: "Enter: on/off  ·  the low battery warning offers Low Power Mode" })
            if (battery.detail) rows.push({ kind: "header", name: "Details" })
            for (const d of battery.details) rows.push({ kind: "stat", glyph: d.icon, name: d.label, summary: d.detail })
            return rows
        }
        return []
    }

    // The brightness and night light rows come from the root search too, so these work on any level
    function activate(it) {
        const l = launcher
        if (it.kind === "brightness") { l.shakeNow(); return true }   // ←/→ or the slider
        if (it.kind === "nightlight") { light.setNight(light.night !== "on"); return true }
        if (it.kind === "lowpower") { battery.setLow(!battery.lowOn); return true }        // Settings › Battery
        if (it.kind === "lowsuggest") { battery.setSuggest(!battery.suggest); return true }
        if (it.kind === "arrange") {      // Settings' window comes next
            l.open = false
            Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/nightdrive", "displays"])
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
    // Once at start: a desktop has none, and its Battery page would only say so
    Sh {
        running: true
        script: 'for d in "${NIGHTDRIVE_SYS_CLASS:-/sys/class}"/power_supply/*; do [ "$(cat "$d/type")" = Battery ] && [ "$(cat "$d/scope" 2>/dev/null)" != Device ] && { echo yes; break; }; done'
        onResult: text => { p.hasBattery = text.trim() === "yes" }
    }
}
