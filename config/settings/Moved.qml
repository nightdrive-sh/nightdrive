import Quickshell

// The pages that have moved here from the launcher, each in a file of its own (SettingsPage.qml). of(id) is null for one
// that hasn't: its rows open the launcher's levels.
Scope {
    id: root
    property string page: ""                // the one that shows
    property bool shows: true               // the window is there to be seen
    readonly property alias appearance: appearance
    readonly property var pages: ({ appearance: appearance, behaviour: behaviour, sound: sound, region: region, displays: displays, claude: claude, system: system })
    readonly property var current: pages[page] || null
    readonly property var controls: current ? current.controls : ({})
    function read() { if (current) current.read() }

    AppearancePage { id: appearance; active: root.shows && root.page === "appearance" }
    BehaviourPage { id: behaviour; active: root.shows && root.page === "behaviour" }
    SoundPage { id: sound; active: root.shows && root.page === "sound" }
    RegionPage { id: region; active: root.shows && root.page === "region" }
    DisplaysPage { id: displays; active: root.shows && root.page === "displays" }
    ClaudePage { id: claude; active: root.shows && root.page === "claude" }
    SystemPage { id: system; active: root.shows && root.page === "system" }
}
