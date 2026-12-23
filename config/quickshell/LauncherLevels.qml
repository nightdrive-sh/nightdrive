import QtQuick
import Quickshell

// The launcher's levels from other files, in one place: each answers the same questions (items, activate, footer,
// entered; the optional ones in Launcher.qml: extShift, extCtrl, extDelete, extMove, topRow, liveText). Kept apart from
// Launcher.qml so a new Levels file goes in this list only, and the launcher's other parts reach one with
// launcher.levels.<name> (Settings moving to an app of its own, #1833, takes its files out of here).
// WifiLevels, BluetoothLevels, PrintersLevels, SoundLevels (Sound, Headphones), DictationLevels (Sound › Dictation), TailscaleLevels, CompanionLevels, HubLevels, BackupLevels, StatusLevels, MirroringLevels, HomeLevels
// (Home Assistant), DefaultAppsLevels, AppKeyLevels (App shortcuts), BehaviourLevels (Mouse, Launcher, Firefox, Computer
// name, Remote login, Notifications, Crash reports, Update channel), RegionLevels, InstallLevels, ToolsLevels (Clipboard, Emoji,
// Snippets), ScreenRecordLevels (Tools › Screen Recording), RemindLevels, ScheduleLevels, RulesLevels (the signal bus's), PlacesLevels, SessionsLevels (Claude Code's), AppearanceLevels (Top bar, Screensaver), BottomBarLevels, DisplayLevels (Display, Battery), GameModeLevels, RemoveLevels, PasswordLevels (with
// 1Password), ThemeLevels (Theme, Background), ClaudeWriteLevels, ClaudeAccessLevels, AskClaudeSettingsLevels, AskClaudeLevels,
// AskClaudeHistoryLevels (Ask Claude's earlier conversations), WebSearchLevels (Open in Browser), GamesLevels (Games, the Xbox button's), AboutLevels, the plugins' and the private extension.
Item {
    id: root
    required property var launcher

    property alias wifi: wifiLv
    property alias bt: btLv
    property alias printers: printersLv
    property alias sound: soundLv
    property alias dictation: dictLv
    property alias ts: tsLv
    property alias companion: compLv
    property alias hub: hubLv
    property alias backup: backupLv
    property alias stats: statsLv
    property alias mirror: mirrorLv
    property alias home: homeLv
    property alias defs: defsLv
    property alias bgApps: bgAppsLv
    property alias akeys: akeysLv
    property alias behave: behaveLv
    property alias region: regionLv
    property alias gameMode: gameModeLv
    property alias cwrite: cwriteLv
    property alias caccess: caccessLv
    property alias caccounts: caccountsLv
    property alias askPrefs: askPrefsLv
    property alias askHint: askHintLv
    property alias ask: askLv
    property alias askHistory: askHistLv
    property alias web: webLv
    property alias inst: instLv
    property alias tools: toolsLv
    property alias screenRec: screenRecLv
    property alias remind: remindLv
    property alias schedule: scheduleLv
    property alias rules: rulesLv
    property alias places: placesLv
    property alias sessions: sessionsLv
    property alias look: lookLv
    property alias bottomBar: bottomLv
    property alias disp: dispLv
    property alias rm: rmLv
    property alias pw: pwLv
    property alias themes: themesLv
    property alias about: aboutLv
    property alias calc: calcLv
    property alias games: gamesLv

    // The installed plugins' level files (their <Name>Levels.qml, TopBar.plugin.levels: Deck's Music) come after the core's
    property var pluginExts: []
    // Personal additions from a private overlay: local/LauncherExtension.qml (not in the repo, see README). It may add
    // root items and whole levels; shell.qml sets the launcher's extSource when the file exists
    readonly property var ext: extLoader.item
    readonly property var exts: [wifiLv, btLv, printersLv, soundLv, dictLv, tsLv, compLv, hubLv, backupLv, statsLv, mirrorLv, homeLv, defsLv, bgAppsLv, akeysLv, behaveLv, regionLv, instLv, toolsLv, screenRecLv, remindLv, scheduleLv, rulesLv, placesLv, sessionsLv, lookLv, bottomLv, dispLv, gameModeLv, rmLv, pwLv, themesLv, gamesLv, cwriteLv, caccessLv, caccountsLv, askPrefsLv, askLv, askHistLv, webLv, aboutLv].concat(pluginExts, ext ? [ext] : [])
    // A plugin's row above the search field (topRow; Deck's player): the first file that has one. ↑ from the list's first
    // row selects it, its keys then go to topKey(event), and Ctrl+Space anywhere to topPress()
    readonly property var topExt: exts.find(e => e.topRow) || null
    function extOf(l) { return exts.find(e => e.levels.indexOf(l) >= 0) || null }
    // A row's every-second value (its `live` / `liveName` key: Wi-Fi's rate, Status), from the Levels file that knows the key
    function liveText(key) { for (const e of exts) { const t = e.liveText ? e.liveText(key) : undefined; if (t !== undefined) return t } return "" }

    WifiLevels { id: wifiLv; launcher: root.launcher }
    BluetoothLevels { id: btLv; launcher: root.launcher }
    PrintersLevels { id: printersLv; launcher: root.launcher }
    SoundLevels { id: soundLv; launcher: root.launcher }
    DictationLevels { id: dictLv; launcher: root.launcher }
    TailscaleLevels { id: tsLv; launcher: root.launcher }
    CompanionLevels { id: compLv; launcher: root.launcher }
    HubLevels { id: hubLv; launcher: root.launcher }
    BackupLevels { id: backupLv; launcher: root.launcher }
    StatusLevels { id: statsLv; launcher: root.launcher }
    RegionLevels { id: regionLv; launcher: root.launcher }
    MirroringLevels { id: mirrorLv; launcher: root.launcher }
    HomeLevels { id: homeLv; launcher: root.launcher }
    DefaultAppsLevels { id: defsLv; launcher: root.launcher }
    BackgroundAppsLevels { id: bgAppsLv; launcher: root.launcher }
    AppKeyLevels { id: akeysLv; launcher: root.launcher }
    BehaviourLevels { id: behaveLv; launcher: root.launcher }
    ClaudeWriteLevels { id: cwriteLv; launcher: root.launcher }
    ClaudeAccessLevels { id: caccessLv; launcher: root.launcher }
    ClaudeAccountsLevels { id: caccountsLv; launcher: root.launcher }
    AskClaudeSettingsLevels { id: askPrefsLv; launcher: root.launcher }
    AskClaudeHint { id: askHintLv; launcher: root.launcher }
    AskClaudeLevels { id: askLv; launcher: root.launcher; hint: askHintLv }
    AskClaudeHistoryLevels { id: askHistLv; launcher: root.launcher; hint: askHintLv }
    InstallLevels { id: instLv; launcher: root.launcher }
    ToolsLevels { id: toolsLv; launcher: root.launcher }
    ScreenRecordLevels { id: screenRecLv; launcher: root.launcher }
    RemindLevels { id: remindLv; launcher: root.launcher }
    ScheduleLevels { id: scheduleLv; launcher: root.launcher }
    RulesLevels { id: rulesLv; launcher: root.launcher }
    PlacesLevels { id: placesLv; launcher: root.launcher }
    SessionsLevels { id: sessionsLv; launcher: root.launcher }
    AppearanceLevels { id: lookLv; launcher: root.launcher }
    BottomBarLevels { id: bottomLv; launcher: root.launcher }
    DisplayLevels { id: dispLv; launcher: root.launcher }
    GameModeLevels { id: gameModeLv; launcher: root.launcher }
    RemoveLevels { id: rmLv; launcher: root.launcher }
    PasswordLevels { id: pwLv; launcher: root.launcher }
    ThemeLevels { id: themesLv; launcher: root.launcher }
    GamesLevels { id: gamesLv; launcher: root.launcher }
    WebSearchLevels { id: webLv; launcher: root.launcher }
    AboutLevels { id: aboutLv; launcher: root.launcher }
    Calculator { id: calcLv; launcher: root.launcher }
    Instantiator {
        id: pluginLevels
        model: TopBar.plugin.levels
        delegate: Loader { source: "file://" + modelData; onLoaded: item.launcher = root.launcher }
        // later: while a file loads, the Instantiator doesn't list its Loader yet (objectAt is null)
        onObjectAdded: Qt.callLater(root.listPluginExts)
        // at once: a removed plugin's file loses its context now, and the launcher's rows, still on its level while closed,
        // would call its items() in the moment before a later list (#4579)
        onObjectRemoved: (index, object) => { root.dropPluginExt(object); Qt.callLater(root.listPluginExts) }
    }
    function listPluginExts() {
        const out = []
        for (let i = 0; i < pluginLevels.count; i++) { const o = pluginLevels.objectAt(i); if (o && o.item) out.push(o.item) }
        pluginExts = out
    }
    function dropPluginExt(loader) {
        const gone = loader ? loader.item : null
        if (gone && pluginExts.indexOf(gone) >= 0) pluginExts = pluginExts.filter(e => e !== gone)
    }
    Loader {
        id: extLoader
        source: root.launcher.extSource
        onLoaded: item.launcher = root.launcher
    }
}
