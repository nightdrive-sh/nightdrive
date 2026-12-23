import QtQuick
import Quickshell
import Quickshell.Io
import qs

// The theme (hypr/scripts/theme): the themes, Nightdrive's and the user's own, the accent colours, and the fonts on trial
Scope {
    id: p
    property var themes: []                // [{ id, name, swatch, own, state: "" | current | changed }]
    property var colors: []                // [{ value, name, swatch, current }]
    property var fonts: []                 // [{ family, installed, current }]
    readonly property var theme: themes.find(t => t.state !== "") || null
    readonly property var color: colors.find(c => c.current) || null
    readonly property var font: fonts.find(f => f.current) || null
    signal themesDone()
    signal colorsDone()
    signal fontsDone()
    readonly property string defaultColor: "violet"

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/theme"
    function readThemes() { themeProc.read() }
    function readColors() { colorProc.read() }
    function readFonts() { fontProc.read() }
    // Shown at once, then written; one can be tried after another
    function useTheme(id) {
        themeProc.changed()
        themes = themes.map(c => Object.assign({}, c, { state: c.id === id ? "current" : "" }))
        Quickshell.execDetached([script, "use", String(id)])
        colorsSoon.restart()
    }
    function useColor(value) {
        colorProc.changed()
        colors = colors.map(c => Object.assign({}, c, { current: c.value === value }))
        Quickshell.execDetached([script, "color", String(value)])
        themesSoon.restart()
    }
    function useFont(family) {
        fontProc.changed()
        fonts = fonts.map(f => Object.assign({}, f, { current: f.family === family }))
        Quickshell.execDetached([script, "font", String(family)])
    }
    function deleteTheme(id) {             // one of the user's own; the values in use stay
        themes = themes.filter(c => c.id !== id)
        Quickshell.execDetached([script, "delete", String(id)])
        themesSoon.restart()
    }
    // A theme brings its colour, and a colour of one's own makes the theme "changed"
    Timer { id: themesSoon; interval: 600; onTriggered: p.readThemes() }
    Timer { id: colorsSoon; interval: 600; onTriggered: p.readColors() }

    // "Inter Variable" is the family's name, Inter the font's
    function fontName(family) { return family.replace(/ Variable$/, "") }

    // #1839, #2061: the font picker is on trial (the UI font is Inter, #3977, and the sizes are made for it; others are tried),
    // so Font shows only where the git-ignored local slot local/trials has a line "font" (docs/make-it-yours.md), not on
    // a channel: dev users would get it too. `nightdrive theme font` works without it. To lift it: true.
    property var trials: []
    readonly property bool fontOnTrial: trials.indexOf("font") >= 0
    FileView {
        path: Quickshell.env("HOME") + "/.config/quickshell/local/trials"; watchChanges: true; onFileChanged: reload(); printErrors: false   // optional (an overlay)
        onLoaded: p.trials = text().split("\n").map(l => l.replace(/#.*/, "").trim()).filter(l => l !== "")
        onLoadFailed: p.trials = []
    }

    Reading {
        id: themeProc
        command: [p.script, "themes"]
        onFound: text => {
            p.themes = text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 6)
                .map(f => ({ id: f[0], name: f[1], swatch: f[2], own: f[4] === "own", state: f[5] }))
            p.themesDone()
        }
    }
    Reading {
        id: colorProc
        command: [p.script, "list"]
        onFound: text => {
            p.colors = text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 3)
                .map(f => ({ value: f[0], name: f[1], swatch: f[2], current: f[3] === "current" }))
            p.colorsDone()
        }
    }
    Reading {
        id: fontProc
        command: [p.script, "fonts"]
        onFound: text => {
            p.fonts = text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 3 && f[0] !== "")
                .map(f => ({ family: f[0], installed: f[1] === "installed", current: f[2] === "current" }))
            p.fontsDone()
        }
    }
}
