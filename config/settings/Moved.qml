import Quickshell

// The pages that have moved here from the launcher, each in a file of its own (SettingsPage.qml). of(id) is null for one
// that hasn't: its rows open the launcher's levels.
Scope {
    id: root
    property string page: ""                // the one that shows
    property bool shows: true               // the window is there to be seen
    property string inside: ""              // the row whose own page is open
    signal said(string text, bool danger)
    readonly property alias appearance: appearance
    readonly property var pages: ({ appearance: appearance, behaviour: behaviour, sound: sound, region: region, displays: displays, claude: claude, system: system,
                                     network: network, bluetooth: bluetooth, apps: apps, backup: backup })
    readonly property var current: pages[page] || null
    readonly property var controls: current ? current.controls : ({})
    function read() { if (current) current.read() }

    AppearancePage { id: appearance; active: root.shows && root.page === "appearance" }
    NetworkPage { id: network; active: root.shows && root.page === "network"; inside: active ? root.inside : ""; onSaid: (text, danger) => root.said(text, danger) }
    AppsPage { id: apps; active: root.shows && root.page === "apps"; inside: active ? root.inside : ""; onSaid: (text, danger) => root.said(text, danger) }
    BackupPage { id: backup; active: root.shows && root.page === "backup"; inside: active ? root.inside : "" }
    BluetoothPage { id: bluetooth; active: root.shows && root.page === "bluetooth" }
    BehaviourPage { id: behaviour; active: root.shows && root.page === "behaviour" }
    SoundPage { id: sound; active: root.shows && root.page === "sound" }
    RegionPage { id: region; active: root.shows && root.page === "region" }
    DisplaysPage { id: displays; active: root.shows && root.page === "displays" }
    ClaudePage { id: claude; active: root.shows && root.page === "claude" }
    SystemPage { id: system; active: root.shows && root.page === "system" }
}
