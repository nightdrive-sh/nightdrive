import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Displays › Arrange displays (#1800, a page of Settings since #5723; ViewPane.qml): the screens as tiles to drag where they
// stand on the desk, as macOS's Arrangement: the laptop's own (dimmed with the lid closed, still movable), the external
// displays and the virtual ones (VNC Display's iPads), the main display with its label (workspaces 1–9), and the shelf of
// virtual screens put away. A drop is saved and applied at once (hypr/scripts/arrange). Beside it the picked screen's own
// settings (ScreenSettings: resolution, scale, refresh rate). Its keys are done by the window's AppKeys, from here.
GridLayout {
    id: view
    required property QtObject c
    property bool shows: true               // seen: the screens are followed only then
    signal said(string text, bool danger)

    // The view's part in the window's keys (ViewPane.qml): the picked screen's choices are its rows
    readonly property Item list: settings
    readonly property var rows: settings.options
    readonly property int index: settings.index
    function pick(i) { settings.pick(i) }
    function open() { settings.use(settings.index) }
    readonly property var own: ({
        Tab: () => cycle(1), "⇧Tab": () => cycle(-1),
        "Ctrl Tab": () => cycle(1), "Ctrl ⇧Tab": () => cycle(-1),
        "←": () => step("left"), "→": () => step("right"), "↑": () => step("above"), "↓": () => step("below"),
        "⇧←": () => step("left"), "⇧→": () => step("right"), "⇧↑": () => step("above"), "⇧↓": () => step("below"),
        m: () => { if (current && current.kind !== "virtual") screens.makeMain(current.id) },
        a: () => toggleAway(current)
    })
    readonly property var ownRepeats: ["Tab", "⇧Tab", "Ctrl Tab", "Ctrl ⇧Tab"]
    // Opened at a section of the choices (Displays' rows Resolution, Scale, Refresh rate) or with a screen picked
    function show(what) {
        const section = { resolution: "Resolution", scale: "Scale", "refresh-rate": "Refresh rate" }[what]
        if (section) settings.wanted = section
        else if (what) picked = what
    }

    // The picked screen: the main one until one is picked, and one that went (a device let go) gives its turn
    property string picked: ""
    readonly property var current: screens.byId(picked) || screens.screens.find(s => s.main && s.on) || screens.screens[0] || null
    function cycle(d) {
        const l = screens.screens
        if (!l.length) return
        const i = Math.max(0, l.findIndex(s => s.id === (current ? current.id : "")))
        picked = l[(i + d + l.length) % l.length].id
    }
    // A screen put away comes back by any arrow
    function step(side) {
        if (!current) return
        if (current.away) toggleAway(current); else screens.step(current.id, side)
    }
    function toggleAway(s) {
        if (!s || s.kind !== "virtual") return
        if (s.away) screens.bringBack(s.id); else screens.putAway(s.id)
    }

    Screens {
        id: screens
        visible: false                                      // no place in the grid
        follows: view.shows
        onChanged: view.said("Arranged", false)
        onErrorChanged: if (error !== "") view.said(error, true)
        onScreensChanged: displayCtl.refresh()              // a reload or a display plugged in: its settings may be new too
    }
    DisplayCtl {
        id: displayCtl
        visible: false
        onApplied: screens.refresh()                        // a new scale or resolution resizes it, and display fits the arrangement
        onErrorChanged: if (error !== "") view.said(error, true)
    }

    // Wide: the picture on the left, a line, the picked screen's panel on the right. Narrow: one under the other
    readonly property bool wide: width >= 640
    columns: wide ? 3 : 1
    columnSpacing: 18; rowSpacing: 14

    ArrangeCanvas {
        Layout.fillWidth: true
        // Narrow, the picture takes its share and the panel the rest: both would fill, and the panel has no height of its own
        Layout.fillHeight: view.wide
        Layout.preferredHeight: view.wide ? -1 : Math.max(220, view.height * 0.46)
        c: view.c
        model: screens
        selected: view.current ? view.current.id : ""
        onPicked: id => { view.picked = id; settings.forceActiveFocus() }
        onRefused: text => view.said(text, true)
    }
    Rectangle {
        visible: view.wide
        Layout.fillHeight: true
        Layout.preferredWidth: 1
        color: view.c.divider
    }
    ScreenSettings {
        id: settings
        Layout.fillHeight: true
        Layout.fillWidth: !view.wide
        Layout.preferredWidth: view.wide ? Math.min(320, view.width * 0.4) : -1
        c: view.c
        ctl: displayCtl
        screen: view.current
        onMakeMain: screens.makeMain(view.current.id)
        onToggleAway: view.toggleAway(view.current)
    }
}
