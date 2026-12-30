import QtQuick
import qs.prefs

// The launcher's Settings › Theme: Themes (Nightdrive's and the ones saved in Theme Editor; ⌘⌫ deletes one of yours),
// Color (the desktop's accent; the launcher recolors at once), Background (the wallpapers, yours and the bundled ones;
// ⌘⌫ moves one of yours to the trash), Font (the fonts on trial, #1839: the menus, launcher and apps change at once)
// and Theme Editor (ThemeEditor.qml: the window background, borders and shadow). Background's rows are drawn as a grid
// by Launcher.qml (grid, once wallLoaded), which also marks wallCurrent there.
// Launcher.qml asks it like DefaultAppsLevels (levels, titles, parents, items, activate, footer, entered), and also
// deleteSelected (⌘⌫, Delete).
Item {
    id: t
    property var launcher: null

    // The themes, colours, fonts and wallpapers, and their writing: prefs/, which Settings' Appearance page uses too. Once
    // read, the selection goes on the open page's current one
    ThemePrefs {
        id: theme
        onThemesDone: t.selectCurrent("themes", (theme.theme || {}).id)
        onColorsDone: t.selectCurrent("themecolor", (color || {}).value)
        onFontsDone: t.selectCurrent("themefont", (font || {}).family)
    }
    Wallpapers {
        id: walls
        onDone: first => { if (first || t.launcher.query === "") t.launcher.selectCurrent(r => r.path === current) }
    }
    readonly property alias wallLoaded: walls.loaded       // Launcher.qml and LauncherWallGrid's
    readonly property alias wallCurrent: walls.current
    function selectCurrent(level, value) {
        const l = launcher
        if (l.level === level && l.query === "") l.selectCurrent(r => r.value === value)
    }

    readonly property var levels: ["theme", "themes", "themecolor", "themefont", "background"]
    readonly property var titles: ({ theme: "Settings › Theme", themes: "Settings › Theme › Themes", themecolor: "Settings › Theme › Color",
                                     themefont: "Settings › Theme › Font", background: "Settings › Theme › Background" })
    readonly property var parents: ({ theme: "settings", themes: "theme", themecolor: "theme", themefont: "theme", background: "theme" })

    function footer(level, query) { return level === "themes" ? "Cmd+Backspace: delete one of yours" : "" }
    function opened() {}
    function entered(level) {
        if (level === "background") walls.read()
        if (level === "theme" || level === "themecolor") theme.readColors()
        if (level === "theme" || level === "themes") theme.readThemes()
        if (level === "theme" || level === "themefont") theme.readFonts()
    }
    function shiftActivate(it) {}

    // Theme: Color with its current value, and Background (the root search finds them too)
    function themeItems() {
        const cur = theme.color, saved = theme.theme, font = theme.font
        return [
            { kind: "nav", name: "Themes", glyph: "swatch-book", target: "themes",
              summary: saved ? saved.name + (saved.state === "changed" ? " · changed" : "") : undefined },
            { kind: "nav", name: "Color", glyph: "palette", target: "themecolor", summary: cur ? cur.name.toLowerCase() : undefined },
        ].concat(theme.fontOnTrial ? [
            { kind: "nav", name: "Font", glyph: "type", target: "themefont", summary: font ? theme.fontName(font.family) : undefined }
        ] : [], [
            { kind: "nav", name: "Background", glyph: "wallpaper", target: "background" },
            { kind: "action", name: "Theme Editor…", glyph: "paint-bucket", cmd: ["qs", "ipc", "call", "themeeditor", "open"] }
        ])
    }

    function items(level, q) {
        if (level === "theme") return { all: themeItems().map(i => ({ item: i, text: i.name,
                                                                      extra: i.name === "Font" ? "typeface" : launcher.settingsAliases[i.name] || "" })) }
        if (level === "themefont") {
            if (theme.fonts.length === 0) return [{ kind: "hint", name: "Loading…" }]
            return { all: theme.fonts.map((f, i) => ({ item: { kind: "themefont", value: f.family, name: theme.fontName(f.family), glyph: "type",
                                                            installed: f.installed,
                                                            summary: f.current ? "current" : !f.installed ? "not installed"
                                                                   : i === 0 ? "default" : undefined }, text: theme.fontName(f.family) })) }
        }
        if (level === "themes") {
            if (theme.themes.length === 0) return [{ kind: "hint", name: "Loading…" }]
            return { all: theme.themes.map(c => ({ item: { kind: "savedtheme", value: c.id, name: c.name, swatch: c.swatch, own: c.own,
                                                        summary: c.state === "current" ? "current" : c.state === "changed" ? "current · changed"
                                                               : c.own ? "yours" : undefined }, text: c.name })) }
        }
        if (level === "themecolor") {
            if (theme.colors.length === 0) return [{ kind: "hint", name: "Loading…" }]
            return { all: theme.colors.map(c => ({ item: { kind: "themecolor", value: c.value, name: c.name, swatch: c.swatch,
                                                        summary: c.current ? "current" : (c.value === theme.defaultColor ? "default" : undefined) }, text: c.name })) }
        }
        if (level === "background") {
            if (!walls.loaded) return [{ kind: "hint", name: "Loading backgrounds… (first time creates previews)" }]
            // "Add new…" first: an image of your own from a file picker
            return { all: [{ item: { kind: "walladd", name: "Add new…" }, text: "Add new", extra: "import file" }]
                .concat(walls.list.map(w => ({ item: Object.assign({ kind: "wall" }, w), text: w.name, extra: w.group }))) }
        }
        return []
    }

    function activate(it) {
        const l = launcher
        if (it.kind === "themecolor") {   // stays open: colors can be tried one after another, and recolor the launcher at once
            l.keepSelection()
            theme.useColor(it.value)
            return true
        }
        if (it.kind === "themefont") {    // stays open: fonts can be tried one after another, the launcher changes at once
            if (!it.installed) { l.shakeNow(); return true }
            l.keepSelection()
            theme.useFont(it.value)
            return true
        }
        if (it.kind === "savedtheme") {   // stays open: themes can be tried one after another
            l.keepSelection()
            theme.useTheme(it.value)
            return true
        }
        if (it.kind === "walladd") {      // the launcher closes while the picker is open; the script reopens Background
            l.open = false
            walls.add()
            return true
        }
        if (it.kind === "wall") {         // the launcher stays open: wallpapers can be tried one after another, Esc closes
            walls.use(it.path)
            return true
        }
        return false
    }
    // ⌘⌫ in Background (bindings.lua → IPC deleteSelected) or Delete: a second press moves your own image to the trash.
    // Only your own images (~/Pictures/Wallpapers, `own` from hypr/scripts/wallpaper list); bundled ones can't be deleted.
    function deleteSelected() {
        const l = launcher
        if (l.level === "themes") {      // a theme of yours: a second press deletes it (the values in use stay)
            const it = l.results[l.selIndex]
            if (!it || it.kind !== "savedtheme" || !it.own) { l.shakeNow(); return true }
            if (!arm("deltheme:" + it.value)) return true
            theme.deleteTheme(it.value)
            if (l.selIndex >= l.results.length) l.select(l.results.length - 1)
            return true
        }
        if (l.level !== "background" || !wallLoaded) return false
        const it = l.results[l.selIndex]
        if (!it || it.kind !== "wall" || !it.own) { l.shakeNow(); return true }
        if (!arm("del:" + it.path)) return true
        walls.remove(it.path)
        if (l.selIndex >= l.results.length) l.select(l.results.length - 1)
        return true
    }
    function arm(key) {
        if (launcher.armed !== key) { launcher.armed = key; disarmTimer.restart(); return false }
        launcher.armed = ""
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (t.launcher) t.launcher.armed = "" }
}
