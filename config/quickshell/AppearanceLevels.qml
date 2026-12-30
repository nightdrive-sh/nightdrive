import QtQuick
import qs.kit
import qs.prefs

// The launcher's Settings › Top bar (opacity, icon colors, highlight, the clock's date format, the N█ logo, which items it shows and
// in what order) and Screensaver (style, start after, screen off after). The values apply as they are chosen, so they
// can be tried one after another. Theme stays in Launcher.qml: Background's wallpapers are a grid of the launcher's own.
// The root search finds both pages' rows too (topbarItems, screensaverItems).
// Launcher.qml asks it like DefaultAppsLevels (levels, titles, parents, items, activate, footer, entered), and also
// moveSelected (Ctrl+Up/Down: Items' order).
Item {
    id: a
    property var launcher: null

    // The values, their choices and their writing: prefs/, which Settings' Appearance page uses too
    BarLook {
        id: bar
        onDone: a.selectCurrent({ baropacity: opacity, barhl: highlight, bardate: date, baricons: icons })
    }
    IdlePrefs {
        id: idle
        onDone: a.selectCurrent({ saverstyle: style, saverafter: saver, screenoff: off })
    }
    // Once read: the selection on the open page's current value
    function selectCurrent(values) {
        const l = launcher
        if (l.query === "" && values[l.level] !== undefined) l.selectCurrent(r => r.value === values[l.level])
    }

    readonly property var levels: ["topbar", "baropacity", "baricons", "barhl", "bardate", "baritems", "screensaver", "saverafter", "screenoff", "saverstyle"]
    readonly property var titles: ({ topbar: "Settings › Top bar", baropacity: "Top bar › Opacity", baricons: "Top bar › Icon colors", barhl: "Top bar › Highlight",
                                     bardate: "Top bar › Date format",
                                     baritems: "Top bar › Items", screensaver: "Settings › Screensaver", saverafter: "Screensaver › Start after",
                                     screenoff: "Screensaver › Screen off after", saverstyle: "Screensaver › Style" })
    readonly property var parents: ({ topbar: "settings", baropacity: "topbar", baricons: "topbar", barhl: "topbar", bardate: "topbar", baritems: "topbar",
                                      screensaver: "settings", saverafter: "screensaver", screenoff: "screensaver", saverstyle: "screensaver" })
    // Rows applied live: kind → its setter
    readonly property var live: ({
        baropacity: v => bar.setOpacity(v), baricons: v => bar.setIcons(v), bariconop: v => bar.setIconOpacity(v),
        barhl: v => bar.setHighlight(v), bardate: v => bar.setDate(v),
        idlesaver: v => idle.setSaver(v), idleoff: v => idle.setOff(v), idlestyle: v => idle.setStyle(v)
    })

    // The lock shows the same screensaver itself (greeter/LockSaver.qml), as no window shows over it
    function footer(level, query) {
        if (level === "baritems") return "Enter: show / hide  ·  Ctrl+Up+Down: reorder"
        if (level === "screensaver" || level === "saverstyle") return "Shows on the lock too, after the same time"
        if (level === "screenoff") return "The session locks then too (with Never, after " + idle.lockWithoutOff + " min)"
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "topbar" || level === "baropacity" || level === "baricons" || level === "barhl" || level === "bardate") bar.read()
        if (level === "screensaver" || level === "saverafter" || level === "screenoff" || level === "saverstyle") idle.read()
    }
    function shiftActivate(it) {}

    function minutes(m) { return m < 0 ? undefined : m === 0 ? "never" : m + " min" }
    // Screensaver: the two idle times with their current values, and a preview
    function screensaverItems() {
        return [
            { kind: "nav", name: "Style", glyph: "sparkles", target: "saverstyle", summary: (idle.styles.find(t => t[0] === idle.style) || [])[1] },
            { kind: "nav", name: "Start after", glyph: "timer", target: "saverafter", summary: minutes(idle.saver) },
            { kind: "nav", name: "Screen off after", glyph: "monitor-off", target: "screenoff", summary: minutes(idle.off) },
            { kind: "action", name: "Preview", glyph: "monitor-play", cmd: idle.previewCommand }
        ]
    }
    // Top bar: sub-items with their current values
    function topbarItems() {
        const logoOn = TopBar.hidden.indexOf("logo") < 0
        return [
            { kind: "nav", name: "Opacity", glyph: "panel-top", target: "baropacity", summary: bar.opacity >= 0 ? bar.opacity + "%" : undefined },
            { kind: "nav", name: "Icon colors", glyph: "contrast", target: "baricons",
              summary: bar.icons !== "" ? (bar.icons === "dark" ? "black" : "white") + " " + bar.iconOpacity + "%" : undefined },
            { kind: "nav", name: "Highlight", glyph: "highlighter", target: "barhl",
              summary: bar.highlight === "theme" ? "theme color" : (bar.highlight || undefined) },
            { kind: "nav", name: "Date format", glyph: "calendar", target: "bardate",
              summary: (bar.dates.find(d => d[0] === bar.date) || [])[1] },
            { kind: "barlogo", name: "Logo", glyph: "square", summary: "opens the Launcher",
              trailGlyph: logoOn ? "check" : "minus", dimmed: !logoOn },
            { kind: "nav", name: "Items", glyph: "layout-list", target: "baritems",
              summary: TopBar.modules.length + " of " + TopBar.allModules.length + " shown" }
        ]
    }

    function items(level, q) {
        const l = launcher
        if (level === "topbar") return { all: topbarItems().map(t => ({ item: t, text: t.name, extra: l.settingsAliases[t.name] || "" })) }
        if (level === "baropacity") {
            // Number in the query → exactly that value; otherwise 100–0 in steps of ten. Current one marked.
            const typed = l.query.trim(), n = parseInt(typed, 10)
            const vals = /^\d+$/.test(typed) && n <= 100 ? [n] : [100, 90, 80, 70, 60, 50, 40, 30, 20, 10, 0]
            return vals.map(v => ({ kind: "baropacity", value: v, name: v + "%", glyph: v === bar.opacity ? "check" : "panel-top",
                                    summary: v === bar.opacity ? "current" : (v === 100 ? "opaque" : v === 0 ? "transparent" : undefined) }))
        }
        if (level === "baricons") {
            const ops = [100, 90, 85, 80, 70, 60, 50]
            return [{ kind: "header", name: "Color" },
                    { kind: "baricons", value: "light", name: "White", glyph: bar.icons === "light" ? "check" : "sun", summary: bar.icons === "light" ? "current" : undefined },
                    { kind: "baricons", value: "dark", name: "Black", glyph: bar.icons === "dark" ? "check" : "moon", summary: bar.icons === "dark" ? "current" : undefined },
                    { kind: "header", name: "Opacity" }]
                .concat(ops.map(v => ({ kind: "bariconop", value: v, name: v + "%", glyph: v === bar.iconOpacity ? "check" : "contrast",
                                        summary: v === bar.iconOpacity ? "current" : undefined })))
        }
        if (level === "barhl") {
            return bar.highlights.map(h => ({
                kind: "barhl", value: h[0], name: h[1], glyph: bar.highlight === h[0] ? "check" : "highlighter",
                summary: bar.highlight === h[0] ? "current" : (h[0] === "theme" ? "default" : undefined) }))
        }
        if (level === "bardate") {
            return bar.dates.map(d => ({ kind: "bardate", value: d[0], name: d[1], glyph: bar.date === d[0] ? "check" : "calendar",
                                          summary: bar.sample(d[2]) + (d[0] === "auto" ? ", " + Regional.name + " (Settings › Region)" : "") }))
        }
        if (level === "baritems") {
            // What the bar shows, in its order (left to right); Enter turns one on or off
            const all = TopBar.allModules.map(m => {
                const on = TopBar.hidden.indexOf(m.name) < 0
                return { item: { kind: "baritem", value: m.name, name: TopBar.moduleLabel(m), glyph: TopBar.moduleGlyph(m),
                                 trailGlyph: on ? "check" : "minus", dimmed: !on }, text: TopBar.moduleLabel(m), extra: m.name }
            })
            if (q === "") return all.map(x => x.item)      // a fixed order: toggling doesn't move rows
            return { all: all }
        }
        if (level === "screensaver") return { all: screensaverItems().map(t => ({ item: t, text: t.name })) }
        if (level === "saverstyle") {
            return idle.styles.map(t => ({ kind: "idlestyle", value: t[0], name: t[1], glyph: t[0] === idle.style ? "check" : t[2],
                                           summary: t[0] === idle.style ? "current" : (t[0] === "random" ? "default" : undefined) }))
        }
        if (level === "saverafter" || level === "screenoff") {
            const cur = level === "saverafter" ? idle.saver : idle.off
            const vals = level === "saverafter" ? idle.saverTimes : idle.offTimes
            return vals.map(v => ({ kind: level === "saverafter" ? "idlesaver" : "idleoff", value: v, name: minutes(v),
                                    glyph: v === cur ? "check" : (level === "saverafter" ? "timer" : "monitor-off"), summary: v === cur ? "current" : undefined }))
        }
        return []
    }

    // Stays open: values can be tried one after another
    function activate(it) {
        // The bar's N█ logo: kept in the same hidden list as the modules (no module is named "logo")
        if (it.kind === "barlogo") { launcher.keepSelection(); TopBar.setHidden("logo", TopBar.hidden.indexOf("logo") < 0); return true }
        if (it.kind === "baritem") { launcher.keepSelection(); TopBar.setHidden(it.value, TopBar.hidden.indexOf(it.value) < 0); return true }
        const l = live[it.kind]
        if (!l) return false
        launcher.keepSelection()
        l(it.value)
        return true
    }
    // Ctrl+Up/Down in Items (empty search): the selected module moves, the selection with it
    function moveSelected(dir) {
        const l = launcher
        if (l.level !== "baritems") return false
        const cur = l.results[l.selIndex]
        if (cur && cur.kind === "baritem" && l.query === "") {
            const j = TopBar.move(cur.value, dir)
            Qt.callLater(() => l.select(j))
        } else l.shakeNow()
        return true
    }
}
