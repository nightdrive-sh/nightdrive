// Quickshell – the top bar (Bar.qml, data in TopBar.qml / ~/.config/topbar) and its menus.
// Clicking a bar module opens its menu below it; a shortcut opens one with  qs ipc call menu toggle <name>  (below its icon too,
// or at the right edge if it has none).
// `qs ipc call bar refresh` updates every bar module now (after a change a module's status would only see later).
// Menus live in <Name>Menu.qml files; shared parts: Theme, Icons, Sh, MenuHeader, MenuRow, MenuSection, MenuNote, Slider.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland
import qs.kit as Kit

ShellRoot {
    id: root
    property string current: ""
    property real anchorX: -1          // icon's horizontal coordinate (logical px); -1 = right edge

    // --- Keyboard navigation: ←/→ switch menu (in the bar's order), ↑/↓ select a row, Enter activates, Esc closes ---
    // An open menu has the whole keyboard (below: keyboardFocus), never a few keys: a Hyprland submap that took
    // only these six left the window being typed in with its letters but not its Enter (#2039)
    property bool navMode: false
    // Menus: <Name>Menu.qml here, a private overlay's in local/ (not in the repo; its bar modules come from
    // ~/.config/topbar/local.modules.jsonc) and the installed plugin folders' (TopBar.plugin.menus: name → path).
    // local/LauncherExtension.qml extends the launcher.
    property var ownMenus: []
    readonly property var menus: ownMenus.concat(Object.keys(TopBar.plugin.menus))
    property var localMenus: []
    property bool localLauncher: false
    Sh {
        command: ["bash", "-c", 'cd "$1" && ls; echo --; ls local 2>/dev/null', "_", Quickshell.shellDir]
        running: true
        onResult: text => {
            const parts = text.split("--\n")
            const names = t => (t || "").split("\n").filter(f => /^[A-Z]\w*Menu\.qml$/.test(f)).map(f => f.charAt(0).toLowerCase() + f.slice(1, -8))
            root.localMenus = names(parts[1])
            root.ownMenus = names(parts[0]).concat(root.localMenus)
            root.localLauncher = (parts[1] || "").split("\n").indexOf("LauncherExtension.qml") >= 0
        }
    }
    property var menuScreen: null      // the screen whose bar was clicked, or the focused one (a shortcut, ⌘⇧Space)
    // The screen Hyprland has the focus on: a menu opened by a key comes up there, not on the first screen
    function focusedScreen() {
        const f = Hyprland.focusedMonitor
        return (f && Quickshell.screens.find(s => s.name === f.name)) || Quickshell.screens[0]
    }
    property var navItem: null         // selected row / toggle
    property var navLastY: null        // its place (navY) when selected: navMove goes on from there once it's gone
                                       // (navItem reads null then)

    // Quickshell (0.3.2) gives each workspace switch (workspacev2) to the screen it takes as focused, and takes that both
    // from focusedmon and from the focused flag in each j/monitors reply. A reply asked for before a focusedmon (on a
    // monitoradded, as screens come up at login or on docking) but read after it set the screen focused before it again:
    // every switch after that went to the laptop's screen, and the external one's bar kept its old number (#3289). So the
    // screens are read again once such events settle, and the fresh reply is the last word.
    Timer { id: monitorsAgain; interval: 400; onTriggered: Hyprland.refreshMonitors() }
    Connections {
        target: Hyprland
        function onRawEvent(ev) {
            if (ev.name === "focusedmon" || ev.name === "monitoraddedv2" || ev.name === "monitorremoved"
                || ev.name === "configreloaded") monitorsAgain.restart()
        }
    }

    ShellNotices {}   // a crash and a failed reload say so; a reload or restart doesn't

    onCurrentChanged: {
        navItem = null
        navLastY = null
        if (current === "") { navMode = false; MenuPointer.pointerAway = false }   // the next menu starts with the mouse's hover
        else if (navMode) keyItem.forceActiveFocus()
    }
    function openNav(i) {
        const order = bar.navOrder()
        const n = order.length
        if (n === 0) return
        const name = order[((i % n) + n) % n]
        menuScreen = focusedScreen()
        anchorX = bar.xOf(name, menuScreen)
        current = name
    }
    function navToggle() {
        if (navMode) { current = ""; return }
        navMode = true
        openNav(Math.max(0, bar.navIndex(current)))
        keyItem.forceActiveFocus()
    }
    function navRows() {
        const out = []
        const walk = it => {
            for (const c of it.children) {
                if (!c.visible) continue
                if (typeof c.navActivate === "function" && c.navEnabled !== false && c.height > 0) out.push(c)
                walk(c)
            }
        }
        if (loader.item) walk(loader.item)
        // Top to bottom, and left to right on one line (Reminders' Done and Later, RemindMenuSection.qml)
        out.sort((a, b) => navY(a) - navY(b) || a.mapToItem(null, 0, 0).x - b.mapToItem(null, 0, 0).x)
        return out
    }
    // The scrolling list (Flickable, ListView) a row is in, or null. Stops at the card's own scroller (menuFlick):
    // that one holds every row.
    function flickOf(it) {
        for (let p = it.parent; p && p !== menuFlick; p = p.parent)
            if (p.contentItem !== undefined && p.contentY !== undefined) return p
        return null
    }
    // A row's place in the menu, top to bottom, in the whole menu's (menuFlick's content) coordinates. A row in a
    // scrolling list of the menu's own counts within the list's box, so a row scrolled out of sight still comes before
    // the rows under the list
    function navY(it) {
        const f = flickOf(it)
        if (!f) return it.mapToItem(menuFlick.contentItem, 0, 0).y
        const y = it.mapToItem(f.contentItem, 0, 0).y
        return f.mapToItem(menuFlick.contentItem, 0, 0).y + y / Math.max(1, f.contentHeight) * f.height
    }
    // Scrolls the row into sight: in the menu's own list first, then the card (a menu taller than the screen)
    function navShow(it) {
        const scroll = f => {
            const y = it.mapToItem(f.contentItem, 0, 0).y
            if (y < f.contentY) f.contentY = y
            else if (y + it.height > f.contentY + f.height) f.contentY = y + it.height - f.height
        }
        const f = flickOf(it)
        if (f) scroll(f)
        if (menuFlick.interactive) scroll(menuFlick)
    }
    function navMove(d) {
        const rows = navRows()
        if (rows.length === 0) return
        let i = rows.indexOf(navItem)
        if (i < 0 && navItem) {
            // The selected row hid (+N more opened the stack): on from where it is, the way the key goes
            const y = navY(navItem)
            const below = rows.findIndex(r => navY(r) > y)
            i = d > 0 ? (below < 0 ? 0 : below) : (below < 0 ? rows.length - 1 : (below - 1 + rows.length) % rows.length)
        } else if (i < 0 && navLastY !== null) {
            // It went (a notification answered with ⏎, the titles around it maybe too): the row now nearest its place
            i = 0
            for (let j = 1; j < rows.length; j++)
                if (Math.abs(navY(rows[j]) - navLastY) < Math.abs(navY(rows[i]) - navLastY)) i = j
        } else i = i < 0 ? (d > 0 ? 0 : rows.length - 1) : (i + d + rows.length) % rows.length
        navSelect(rows[i])
        if (i === 0) menuFlick.contentY = 0   // back at the first row: the header shows again
    }
    // Selects a row (null: none)
    function navSelect(it) {
        if (navItem) navItem.navSelected = false
        navItem = it
        navLastY = it ? navY(it) : null
        if (it) { it.navSelected = true; navShow(it) }
    }
    // A row with buttons of its own (a notification's, NotificationCard.qml) picks them with h l and Tab: its
    // navSide(d) moves along them and returns false when it has none, so h l are ← → there, and Tab the next row
    function navSide(d) {
        return !!navItem && typeof navItem.navSide === "function" && navItem.navSide(d)
    }
    function navAct(a) {     // a: left | right | up | down | enter | h | l | tab | backtab | esc
        if (!navMode) return false
        if (a === "h" || a === "l") { if (!navSide(a === "l" ? 1 : -1)) navAct(a === "l" ? "right" : "left") }
        else if (a === "tab" || a === "backtab") { if (!navSide(a === "tab" ? 1 : -1)) navMove(a === "tab" ? 1 : -1) }
        else if (a === "left")  openNav(bar.navIndex(current) - 1)
        else if (a === "right") openNav(bar.navIndex(current) + 1)
        else if (a === "up")    navMove(-1)
        else if (a === "down")  navMove(1)
        else if (a === "enter") { if (navItem) navItem.navActivate() }
        else if (a === "esc")   menuEscape()
        else return false
        return true
    }
    // Esc: a menu with something open inside it (Tailscale's machine) closes that first. Its navEscape() returns the row
    // the arrows select then (or true), false when there was nothing to close
    function menuEscape() {
        const back = loader.item && typeof loader.item.navEscape === "function" ? loader.item.navEscape() : false
        if (!back) { current = ""; return }
        if (navMode && typeof back === "object" && typeof back.navActivate === "function") {
            navSelect(back)
        }
    }
    function navKey(event) {
        // j k as ↓ ↑, h l as ← → (kit/SharedKeys.js), but only bare: ⌘J and the like are the desktop's
        const bare = !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        const a = { [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down", [Qt.Key_Return]: "enter", [Qt.Key_Enter]: "enter", [Qt.Key_Escape]: "esc",
                    [Qt.Key_Tab]: "tab", [Qt.Key_Backtab]: "backtab" }[event.key]
                  || (bare ? { [Qt.Key_J]: "down", [Qt.Key_K]: "up", [Qt.Key_H]: "h", [Qt.Key_L]: "l" }[event.key] : undefined)
        if (a && navAct(a)) event.accepted = true
    }
    IpcHandler {
        target: "menu"
        // toggleAt: x = the icon's centre, the menu opens below it (the bar calls clickMenu directly)
        function toggleAt(name: string, x: int): void { root.clickMenu(name, x, null) }
        // toggle: opened by a shortcut (e.g. ⌘Esc -> power). Opens in keyboard mode so Esc closes and arrows/Enter work.
        function toggle(name: string): void {
            // Only a menu that exists: a plugin's isn't listed while the plugin isn't installed
            if (root.current !== name && root.menus.indexOf(name) < 0) return
            root.menuScreen = root.focusedScreen()
            root.anchorX = bar.xOf(name, root.menuScreen)      // below its bar icon; -1 (no icon in the bar) = the right edge
            const opening = root.current !== name
            root.navMode = opening
            root.current = opening ? name : ""
        }
        function close(): void { root.current = "" }
        function nav(): void { root.navToggle() }
        function navkey(a: string): string { root.navAct(a); return root.current + " | " + (root.navItem ? (root.navItem.label || root.navItem.title || "?") : "-") }   // testing / scripts
    }

    IpcHandler {
        target: "bar"
        function refresh(): void { TopBar.refresh("") }
        function refreshModule(name: string): void { TopBar.refresh(name) }
        // Hyprland sends no event when a workspace gets a new id (⌘⌥⇧1–0, hypr/bindings.lua): read them again, and the
        // windows too, which still point at the old workspace (the bar's numbers would show it empty)
        function workspaces(): void { Hyprland.refreshWorkspaces(); Hyprland.refreshMonitors(); Hyprland.refreshToplevels() }
    }

    // A click on a bar module. The menu also takes the keyboard (Esc closes, arrows/Enter work as with ⌘⇧Space).
    function clickMenu(name, x, screen) {
        anchorX = x
        menuScreen = screen
        const opening = current !== name
        // The Wifi menu has a password field: the keys are its own, no arrow-key navigation
        navMode = opening && name !== "wifi"
        current = opening ? name : ""
    }

    Bar {
        id: bar
        current: root.current
        menus: root.menus
        launcherOpen: launcher.open
        onMenuClicked: (name, x, screen) => root.clickMenu(name, x, screen)
        onMoveStarted: root.current = ""
    }
    // Every Claude session in a row at the bottom of the main screen, with quick tasks and Ask Claude: the bottom bar (Settings › Bottom bar)
    SessionsBar {}
    // The "…" menu lists the modules that didn't fit on its screen's bar
    Binding { target: TopBar; property: "overflow"; value: bar.tuckedOf(root.menuScreen) }

    // Ask Claude at the bottom centre of the focused screen, on a surface of its own (AskClaudeStack.qml, #5486)
    AskClaudeStack {
        AskClaudeToast {
            id: askToast
            // a password prompt or Claude's long card goes over it and takes the keys (a short card comes into it)
            stepAside: polkit.asking || (confirm.open && !confirm.inlined)
            // Both would want the keyboard, so the launcher closes, but only once the toast is on screen (drawn): closing
            // it first left a frame or two with neither, a flash (#1895).
            // handOff closes it anyway if that frame doesn't come (the toast stepped aside for a password prompt).
            onAskingChanged: if (asking && launcher.open) handOff.restart()
            onDrawn: if (handOff.running) { handOff.stop(); launcher.open = false }
        }
    }
    // Toasts below the bar (ToastStack.qml), stacked in this order. These on the main screen (#3741), as the
    // notifications; the dictation's card and cleaning mode's countdown below on the focused one, where you type or clean
    ToastStack {
        id: toasts
        onMain: true
        AlarmCard {}    // an alarm on the signal bus, until acknowledged (config/signals/alarms.py)
        Osd {}
        RemindToast {}  // a quick reminder that came due (hypr/scripts/remind, launcher › Tools › Remind)
        HoldCard {}     // Sleep, Lock, Shut down… held by a rule on the signal bus (config/signals/holds.py)
    }
    ToastStack {
        DictationToast { ask: askToast }   // the dictation's card (or the sessions bar's button, for Claude)
        CleanToast {}   // cleaning mode's countdown (hypr/scripts/clean-input)
    }

    Timer { id: handOff; interval: 250; onTriggered: launcher.open = false }

    NotificationPopups {}

    BatteryWatch {}
    GameWatch {}
    DeviceSounds {}

    Picker {}

    PowerDialog {}

    CodeDialog {}

    // The installed plugins' windows of their own (their <Name>Dialog.qml, TopBar.plugin.dialogs: Tasks' New task),
    // each opened over its own IPC target. A LazyLoader, as a plain Loader takes only Items and these are windows
    Instantiator {
        model: TopBar.plugin.dialogs
        delegate: LazyLoader { active: true; source: "file://" + modelData }
    }

    AirPodsSettings {}

    ThemeEditor {}

    SharePicker {}

    ClaudeWrite {}

    ClaudeConfirm { id: confirm }

    Drawer {}

    PolkitWatch { id: polkit }

    Launcher {
        id: launcher
        // a password prompt or Claude's card goes over it
        stepAside: polkit.asking || (confirm.open && !confirm.inlined)
        extSource: root.localLauncher ? "local/LauncherExtension.qml" : ""
        onOpenMenu: name => { root.menuScreen = root.focusedScreen(); root.anchorX = bar.xOf(name, root.menuScreen); root.navMode = name !== "wifi"; root.current = name }   // below its bar icon (-1 = none: right edge)
    }
    // An open bar menu (the core's or a plugin's) and Ask Claude's toast close when the launcher opens: their keyboard
    // focus would otherwise keep the keys from the launcher. A Connections: an
    // onOpenChanged on the Launcher instance above didn't run (Launcher has its own).
    Connections {
        target: launcher
        function onOpenChanged() { if (launcher.open) { root.launcherScreen = root.focusedScreen().name; root.current = ""; askToast.close() } }
    }
    // A click on another screen closes the launcher too. It has no screen of its own: Hyprland puts it on the focused one.
    property string launcherScreen: ""
    OutsideClick {
        active: launcher.visible
        exceptScreen: root.launcherScreen
        onClicked: launcher.open = false
    }

    // A click on another screen closes the menu too; their bars stay clickable (a module there opens its menu at once)
    OutsideClick {
        active: root.current !== "" && !polkit.asking
        exceptScreen: (root.menuScreen || Quickshell.screens[0]).name
        topMargin: Theme.barHeight
        onClicked: root.current = ""
    }

    PanelWindow {
        visible: root.current !== "" && !polkit.asking   // the password prompt is a window: it can't get above an overlay
        screen: root.menuScreen || Quickshell.screens[0]
        anchors { top: true; bottom: true; left: true; right: true }
        margins { top: Theme.barHeight }   // the top bar stays clickable
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "nightdrive-menu"   // hyprland.lua blurs behind a bare menu's translucent cards
        // The whole keyboard while it is open: Hyprland gives an OnDemand layer the keyboard as it maps (a click on another
        // window, which would take it back, closes the menu first: OutsideClick). Not Exclusive: Hyprland then sends every
        // click, on every screen, to the menu, and neither the bar nor another screen could close it (#2039).
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand

        // A menu dragging a file out (FerryMenu, NotificationsMenu: dragging > 0) takes input only on its card meanwhile, so the drop reaches
        // the windows below
        mask: loader.item && loader.item.dragging > 0 ? cardMask : null
        property Region cardMask: Region { item: card }

        // Clicking outside the menu closes it
        MouseArea { anchors.fill: parent; onClicked: root.current = "" }
        Item { id: keyItem; anchors.fill: parent; focus: true; Keys.onEscapePressed: root.menuEscape(); Keys.onPressed: event => { MenuPointer.moved(event); root.navKey(event) } }

        Rectangle {
            id: card
            // A bare menu (property bare: true, e.g. NotificationsMenu) draws its own cards: no background or padding here
            readonly property bool bare: loader.item ? loader.item.bare === true : false
            anchors { top: parent.top; topMargin: card.bare ? 10 : 6 }
            // a menu can request a wider card; never wider than the screen (a narrow VM window)
            width: Math.min(loader.item && loader.item.preferredWidth ? loader.item.preferredWidth : 320, parent.width - 20)
            // Center below the icon, but keep a 10 px margin from the screen edges
            x: root.anchorX < 0 ? parent.width - width - 10
                                : Math.max(10, Math.min(parent.width - width - 10, root.anchorX - width / 2))
            // 10 px top and 16 px bottom margin. Never taller than the screen below the bar (a low display, a long System or
            // Display menu): the menu then scrolls in menuFlick, so every menu gets it without a scroller of its own.
            readonly property real fullHeight: loader.item ? loader.item.implicitHeight + (bare ? 0 : 26) : 0
            height: Math.min(fullHeight, parent.height - anchors.topMargin - 10)
            radius: 10
            color: bare ? "transparent" : Theme.bg
            border.width: 0   // no border (the dividers inside the menu stay)
            Keys.onEscapePressed: root.menuEscape()

            MouseArea { anchors.fill: parent }   // a click inside the card doesn't close the menu
            // A real move of the mouse over the menu brings back its hover colour a key put away (MenuPointer.qml)
            Kit.AppPointer { c: MenuPointer }

            // Interactive only when the menu doesn't fit: otherwise a drag or wheel stays the menu's own (sliders, its lists)
            Flickable {
                id: menuFlick
                anchors.fill: parent
                contentHeight: card.fullHeight
                interactive: card.fullHeight > card.height + 0.5
                clip: interactive
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick
                TouchScroll { view: menuFlick; enabled: menuFlick.interactive }
                // A new menu starts at its top
                Connections { target: root; function onCurrentChanged() { menuFlick.contentY = 0 } }

                // 18 px at the sides: a MenuRow's highlight reaches 8 px out of it (MenuRow.qml's reach), leaving 10
                Loader {
                    id: loader
                    anchors { top: parent.top; left: parent.left; right: parent.right; leftMargin: card.bare ? 0 : 18; rightMargin: card.bare ? 0 : 18
                              topMargin: card.bare ? 0 : 10 }
                    source: root.current === "" ? ""
                          : TopBar.plugin.menus[root.current] ? "file://" + TopBar.plugin.menus[root.current]
                          : (root.localMenus.indexOf(root.current) >= 0 ? "local/" : "") + root.current.charAt(0).toUpperCase() + root.current.slice(1) + "Menu.qml"
                }
            }
            Connections {
                target: loader.item
                ignoreUnknownSignals: true
                function onClose() { root.current = "" }
                function onOpenMenu(name) { root.current = name }   // the "…" menu (OverflowMenu): a module's, in its place
            }
            // Opened with the keys, a menu may start on a row of its own choosing (its navStart(), or null): the
            // notifications' first one waiting for an answer, a pairing request's Confirm two keys away (#5391)
            Connections {
                target: loader
                function onLoaded() {
                    Qt.callLater(() => {
                        const it = loader.item
                        if (root.navMode && !root.navItem && it && typeof it.navStart === "function") root.navSelect(it.navStart())
                    })
                }
            }
        }
    }
}
