pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Menu colours. The theme colour (Settings › Theme › Color) is read from ~/.cache/nightdrive/theme.json,
// written by hypr/scripts/theme; changes show up immediately. Defaults (violet, the same as BASE in that script) if the file doesn't exist.
Singleton {
    id: t
    property var c: ({})
    FileView {
        path: Quickshell.env("HOME") + "/.cache/nightdrive/theme.json"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: { try { t.c = JSON.parse(text()) } catch (e) {} }
    }

    readonly property color bg:      "#0b0b0d"                    // menu background
    readonly property color hover:   c.hover   || "#1f1528"       // row under the mouse
    readonly property color card:    c.card    || "#16121b"       // a card inside a menu (Ferry's list)
    readonly property color sel:     c.sel     || "#35253d"       // selected/active row (same as the active workspace)
    readonly property color border:  c.border  || "#3a2f45"
    readonly property color text:    c.text    || "#c9bdd3"
    readonly property color dim:     c.dim     || "#9486a3"
    readonly property color muted:   c.muted   || "#aea3b5"       // notification text
    readonly property color off:     Qt.darker(dim, 2.0)          // a muted level's bar (OSD, sliders): dark, so off doesn't pass for on
    readonly property color accent:  c.accent  || "#e0bff2"       // selected text and icons
    readonly property color title:   "#ffffff"                    // notification titles: white reads first over the tinted text
    readonly property color primary: c.primary || "#c071eb"       // borders and highlights (the theme's main colour)
    readonly property color danger:  "#f7768e"                    // state colours (Tokyo Night red / orange / green); the theme doesn't change them
    readonly property color warning: "#ff9e64"
    readonly property color caution: "#e0af68"                    // yellow: the middle step of a three-step meter (SystemMenu)
    readonly property color ok:      "#9ece6a"
    readonly property color launcherBg: c.launcherBg || "#f7171822"   // the terminals' background and opacity (`nightdrive theme set background`)
    // The UI's font: Inter (Fedora's rsms-inter-vf-fonts), or another from `nightdrive theme font FAMILY` (theme.json).
    // Nightdrive's monospace stays for what lines up in columns or is typed as is: code, paths, commands, the wordmarks.
    readonly property string font:   c.font || "Inter Variable"
    readonly property string mono:   "JetBrains Mono"
    // The sizes and weights below are drawn for Inter. Another font looks bigger or smaller, heavier or lighter at the same
    // numbers, so each font in the theme script's FONT_FIT has a scale and a weight shift (#3861), written to theme.json
    // with it: one table of sizes for every font, instead of one per font.
    readonly property real fontScale: c.fontScale || 1
    readonly property int weightShift: c.weightShift || 0
    function px(n) { return Math.round(n * fontScale) }
    function w(n) { return Math.max(100, Math.min(900, n + weightShift)) }
    // Text sizes by role, Tasks' (#3977): use these, not numbers, so every app and menu reads the same. An icon's glyph
    // isn't text and keeps its pixel size.
    readonly property QtObject size: QtObject {
        readonly property int caption: t.px(11)   // section titles in capitals, counts, a key's hint, small print
        readonly property int small: t.px(12)     // a row's second line, buttons, chips, notes under a field
        readonly property int body: t.px(13)      // rows in a list, fields, labels: most of a window
        readonly property int text: t.px(14)      // the main text: the sidebar's rows, a search field, long text to read
        readonly property int lead: t.px(15)      // a row or card that leads (a task's title, a dialog's question)
        readonly property int large: t.px(16)     // a pane's own heading, a big number in a row
        readonly property int heading: t.px(17)   // a section's heading on a page, a prompt's title
        readonly property int display: t.px(20)   // a page's second heading, a big figure
        readonly property int title: t.px(26)     // a page's heading (AppPageHeader; 21 when compact, titleCompact)
        readonly property int titleCompact: t.px(21)
    }
    readonly property QtObject weight: QtObject {
        readonly property int normal: t.w(Font.Normal)
        readonly property int medium: t.w(Font.Medium)       // a name or title in a row, a button's label
        readonly property int demibold: t.w(Font.DemiBold)   // the picked row, a heading, a strong button
        readonly property int bold: t.w(Font.Bold)           // today in a calendar, a count that must stand out
    }
    readonly property int barHeight: 36                           // the top bar (Bar.qml)
    readonly property int pillHeight: barHeight - 10              // a highlight in a bar: workspaces, modules, session chips
    // The launcher's card and Ask Claude's, which takes over from it, have their top edge here, as a fraction of the
    // screen's height: one place for both, so going from one to the other doesn't jump (#1895)
    readonly property real cardTop: 0.15
    readonly property int notchWidth: 190                         // about the MacBook's notch (14", scale 2), centred on the top edge
}
