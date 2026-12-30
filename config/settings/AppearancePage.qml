import Quickshell
import qs
import qs.prefs

// Appearance: the theme, the top bar, the bottom bar and the screensaver (the launcher's ThemeLevels, AppearanceLevels and
// BottomBarLevels)
SettingsPage {
    id: page
    readonly property alias walls: walls            // WallGrid's
    function read() {
        theme.readThemes(); theme.readColors(); theme.readFonts()
        bar.read()
        idle.read()
        bottom.readSound(); claude.running = true
    }
    ThemePrefs { id: theme }
    Wallpapers { id: walls }
    BarLook { id: bar }
    BarItems { id: items }
    IdlePrefs { id: idle }
    BottomBarPrefs { id: bottom }
    // What the bar in the desktop's shell knows by itself (Claude.qml): Claude Code is here, or a session of it runs
    Sh {
        id: claude
        script: '[ -x "$HOME/.local/bin/claude" ] && echo here; pgrep -x claude >/dev/null && echo runs'
        onResult: text => { bottom.claude = /here/.test(text); bottom.sessionsRun = /runs/.test(text) }
    }
    Settled { id: barOpacity; from: Math.max(0, bar.opacity) / 100; onSave: v => bar.setOpacity(Math.round(v * 100)) }
    Settled { id: iconOpacity; from: Math.max(0, bar.iconOpacity) / 100; onSave: v => bar.setIconOpacity(Math.round(v * 100)) }

    function minutes(m) { return m < 0 ? "" : m === 0 ? "Never" : m + " min" }
    // A part that can't show says what is missing
    function part(key) {
        const why = bottom.missing[key]
        return { kind: "switch", on: why === "" && bottom.chosen(key), set: on => bottom.setPart(key, on), off: why !== "" || !bottom.on || !bottom.usable(key), note: why || undefined }
    }
    function named(pairs) { return pairs.map(p => ({ id: p[0], name: p[1] })) }
    function times(list) { return list.map(m => ({ id: m, name: minutes(m) })) }

    controls: ({
        "themes": { kind: "choice", stay: true, value: (theme.theme || {}).id,
            text: theme.theme ? theme.theme.name + (theme.theme.state === "changed" ? " · changed" : "") : "",
            options: theme.themes.map(t => ({ id: t.id, name: t.name, color: t.swatch, detail: t.own ? "Yours" : "" })),
            pick: id => theme.useTheme(id) },
        "color": { kind: "choice", stay: true, value: (theme.color || {}).value, swatch: (theme.color || {}).swatch,
            options: theme.colors.map(t => ({ id: t.value, name: t.name, color: t.swatch })), pick: v => theme.useColor(v) },
        "font": { kind: "choice", stay: true, value: (theme.font || {}).family,
            options: theme.fonts.filter(f => f.installed).map(f => ({ id: f.family, name: theme.fontName(f.family) })), pick: v => theme.useFont(v) },
        "background": { kind: "grid" },

        "top-bar-items": { kind: "page", text: items.modules.length + " of " + items.allModules.length,
            rows: items.allModules.map(m => ({ id: m.name, name: items.moduleLabel(m), glyph: items.moduleGlyph(m),
                on: items.hidden.indexOf(m.name) < 0, set: on => items.setHidden(m.name, !on), move: d => items.move(m.name, d) })) },
        "top-bar-opacity": { kind: "slider", off: bar.opacity < 0, value: barOpacity.value, set: v => barOpacity.set(v) },
        "top-bar-icons": { kind: "choice", value: bar.icons, options: named(bar.iconColors), pick: v => bar.setIcons(v) },
        "top-bar-icon-opacity": { kind: "slider", off: bar.iconOpacity < 0, value: iconOpacity.value, set: v => iconOpacity.set(v) },
        "top-bar-highlight": { kind: "choice", value: bar.highlight, options: named(bar.highlights), pick: v => bar.setHighlight(v) },
        "top-bar-date": { kind: "choice", value: bar.date, pick: v => bar.setDate(v),
            options: bar.dates.map(d => ({ id: d[0], name: d[1], detail: bar.sample(d[2]) })) },
        "top-bar-logo": { kind: "switch", on: items.hidden.indexOf("logo") < 0, set: on => items.setHidden("logo", !on) },

        "bottom-bar": { kind: "switch", on: bottom.on, set: on => bottom.setOn(on), note: bottom.about },
        "bottom-bar-sessions": part("sessions"),
        "bottom-bar-new": part("new"),
        "bottom-bar-tasks": part("quick"),
        "bottom-bar-ask": part("ask"),
        "bottom-bar-sound": { kind: "switch", on: bottom.sound !== "off", set: on => bottom.setSound(on), off: !bottom.shows("sessions"), note: bottom.soundAbout },

        "screensaver-style": { kind: "choice", value: idle.style, pick: v => idle.setStyle(v),
            options: idle.styles.map(s => ({ id: s[0], name: s[1], glyph: s[2] })) },
        "screensaver-after": { kind: "choice", value: idle.saver, options: times(idle.saverTimes), text: minutes(idle.saver), pick: v => idle.setSaver(v) },
        "screen-off": { kind: "choice", value: idle.off, options: times(idle.offTimes), text: minutes(idle.off), pick: v => idle.setOff(v),
            note: idle.off === 0 ? "Locks after " + idle.lockWithoutOff + " min" : "Also locks" },
        "screensaver-preview": { kind: "action", run: () => Quickshell.execDetached(idle.previewCommand) }
    })
}
