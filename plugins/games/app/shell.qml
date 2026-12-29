import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "kit/FilePath.js" as FilePath

// Games, Nightdrive's window for the games on this computer (#3530): their covers in a grid, Enter (or the
// controller's A) plays the picked one. The list and the starting are the core's (hypr/scripts/games, through
// Store.qml); a card is GameCard.qml. The controller's Xbox button opens it in the controller's mode (`games tv`: LB
// and RB by the tabs, A and B), and hypr/scripts/gamepad-home sends the controller's moves here over IPC (pad) while it shows.
// Once a game starts the window closes, so the game has the screen and the controller. No key hints at the foot: the
// keys are the console's own and the README's, and the covers have the room.
// Two views (#4453): Installed, what plays now (and what Steam downloads), where it opens first, and Library, every game you
// own in Steam too, the uninstalled ones dimmed; A on one of those, twice, opens Steam's install dialog. Tab, or LB and RB,
// switch them (ViewTabs.qml), and each keeps its own picked game.
// A game's page (#5940; GamePage.qml), what is known of the picked one and what can be done with it, its settings in Steam too
// (#6044; GameSettings.qml): I, or the controller's X.
// Beside the name, Steam's Big Picture (#5946; BigPictureButton.qml): B, or the Xbox button held (the core's gamepad-home).
// At the top right the switch of Game Mode while playing (#4589; GameMode.qml its state, GameModeSwitch.qml its looks): M, or the
// controller's Y. On a machine without the performance profile it isn't there.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Games"
        implicitWidth: 1240     // as hyprland.lua's rule, which floats it in the middle
        implicitHeight: 800
        color: c.bg
        onClosed: win.quit()

        AppLook { id: c }
        readonly property QtObject look: c
        Store {
            id: store
            onStarted: (name, running, installing) => {
                toast.show(installing ? "Opening Steam's install dialog for " + name + "…"
                                      : (running ? "Switching to " : "Starting ") + name + "…")
                closeTimer.restart()
            }
            onOpened: name => { toast.show("Opening " + name + "'s settings in Steam…"); closeTimer.restart() }
            onErrorChanged: if (error !== "") toast.show(error, { danger: true })
        }
        GameSettings {
            id: gameSettings
            cmd: store.cmd
            // A moment late: a new list goes by its first game before the picked one is back
            readonly property string of: win.onPage && win.picked.source === "steam" && win.picked.state === "installed" ? win.picked.id : ""
            onOfChanged: settle.restart()
            Timer { id: settle; interval: 60; onTriggered: gameSettings.look(gameSettings.of) }
            onFailed: why => toast.show(why, { danger: true })
        }
        GameMode {
            id: gameMode
            onFailed: why => toast.show(why, { danger: true })
        }
        // A moment for the toast, then away: the game's window comes up in the window's place
        Timer { id: closeTimer; interval: 900; onTriggered: win.quit() }

        // The window's own close, a started game's too: the next start has the view alone (GamesKeep)
        function quit() { gamesKeep.close(); Qt.quit() }
        property bool tv: false                        // the controller's mode (`games tv`): LB RB by the tabs, A and B
        // Sizes follow the window: the kit's own in the floating window (1240 wide), up to 1.8 times that full screen
        // (⌘⇧F), where the covers and the title are seen from further away
        readonly property real k: Math.max(1, Math.min(1.8, width / 1240))
        readonly property int coverWidth: Math.round(170 * k)
        readonly property int gap: Math.round(32 * k)
        readonly property int margin: Math.round(36 * k)
        readonly property var views: ["Installed", "Library"]
        property int view: 0                           // Installed at first, then the one it was closed in (GamesKeep)
        readonly property var shown: view === 0 ? store.installed : store.library
        readonly property var picked: shown[grid.currentIndex] || null
        // Each view's picked game, by its id (and its place, should it go): kept on the user's moves only, as a new
        // list (every 5 s while Steam downloads) or the other view's resets the grid to its first card
        property var kept: [{ id: "", index: 0 }, { id: "", index: 0 }]

        // A path as a URL, each part encoded: a cover's path with #, ? or % in it would load nothing (#4805)
        // A game not installed (Library) asks for a second press, or the toast's Install: installing starts Steam (a
        // minute under FEX on an ARM Mac) and a download, too much for a stray Enter, Space or double-click while
        // looking around the library (#5628). The second press must come for the same game while the toast shows.
        property string armedId: ""
        Timer { id: armTimer; interval: 7000; onTriggered: win.armedId = "" }   // the toast's time with a button
        // The picked game's page over the covers. It is the picked game's still when the list is read again
        property bool paged: false
        readonly property bool onPage: paged && picked !== null
        function openPage() { if (picked) { gamePage.first(); paged = true } }
        function turnPage() { if (onPage) paged = false; else openPage() }
        // Back: from a setting's choices to the page, from it to the covers, from them out
        function back() { if (!onPage) win.quit(); else if (!gamePage.leave()) paged = false }
        function beside(step) {
            const i = grid.currentIndex + step
            if (i < 0 || i >= shown.length) return
            grid.currentIndex = i
            gamePage.first()
            keep()
        }
        function properties() {
            if (closeTimer.running || store.launching) return
            store.properties(picked)
        }
        function play() {
            const g = picked
            if (!g || closeTimer.running || store.launching) return
            if (g.state === "library" && armedId !== g.id) {
                armedId = g.id
                armTimer.restart()
                toast.show((tv ? "A" : "Enter") + " again to install " + g.name + " in Steam",
                           { action: "Install", run: () => win.install(g) })
                return
            }
            install(g)
        }
        function install(g) {
            armedId = ""
            armTimer.stop()
            if (closeTimer.running || store.launching) return
            store.launch(g)
        }
        function move(dir) {
            if (!shown.length) return
            if (onPage) { gamePage.move(dir); return }
            if (dir === "left") grid.moveCurrentIndexLeft()
            else if (dir === "right") grid.moveCurrentIndexRight()
            else if (dir === "up") grid.moveCurrentIndexUp()
            else if (dir === "down") grid.moveCurrentIndexDown()
            keep()
        }
        function keep() {
            const g = shown[grid.currentIndex]
            const now = { id: g ? g.id : "", index: grid.currentIndex }
            kept = kept.map((k, v) => v === view ? now : k)
        }
        function restore() {
            if (!shown.length) return
            const k = kept[view]
            let i = shown.findIndex(g => g.id === k.id)
            if (i < 0) i = Math.max(0, Math.min(k.index, shown.length - 1))
            grid.currentIndex = i
            grid.positionViewAtIndex(i, GridView.Contain)
        }
        function enter() { if (onPage) gamePage.act(); else play() }
        function setView(v) {
            paged = false
            v = Math.max(0, Math.min(views.length - 1, v))
            if (v === view) return
            keep()
            view = v
            restore()
            grid.forceActiveFocus()
        }

        IpcHandler {
            target: "games"
            // `games tv`: the controller's mode, with LB and RB by the tabs
            function tv(on: bool): void { win.tv = on; grid.forceActiveFocus() }
            // The controller (gamepad-home): up, down, left, right, a, b, lb, rb (the views), x (a game's page), y (Game Mode). "ok"
            function pad(button: string): string {
                if (win.onPage && gamePage.typing) gamePage.pad(button)
                else if (button === "a") win.enter()
                else if (button === "b") win.back()
                else if (button === "lb") win.setView(win.view - 1)
                else if (button === "rb") win.setView(win.view + 1)
                else if (button === "x") win.turnPage()
                else if (button === "y") gameMode.toggle()
                else win.move(button)
                return "ok"
            }
        }
        Shortcut { sequence: "Ctrl+Q"; onActivated: win.quit() }

        // The picked game's wide picture behind everything, faint, fading into the window's colour at the foot; a game
        // without one (a game of your own with only X-Nightdrive-Cover) has its cover there, cropped to the width
        Image {
            id: hero
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: parent.height * 0.7
            readonly property string path: win.picked ? win.picked.hero || win.picked.cover || "" : ""
            source: FilePath.url(path)
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            opacity: status === Image.Ready ? 0.22 : 0
            Behavior on opacity { NumberAnimation { duration: 250 } }
        }
        Rectangle {
            anchors.fill: hero
            gradient: Gradient {
                GradientStop { position: 0.3; color: "transparent" }
                GradientStop { position: 1.0; color: c.bg }
            }
        }

        AppTitle {
            id: title
            c: c
            text: "Games"
            pixelSize: Math.round(c.logoSize * win.k)     // the kit's logo, growing with the window; not the UI font's scale
            anchors { left: parent.left; top: parent.top; leftMargin: win.margin; topMargin: Math.round(22 * win.k) }
        }
        BigPictureButton {
            anchors { left: title.right; leftMargin: Math.round(22 * win.k); verticalCenter: title.verticalCenter }
            visible: store.bigPicture
            c: win.look
            k: win.k
            tv: win.tv
            room: tabs.x - x - Math.round(16 * win.k)
            onClicked: store.openBigPicture()
        }
        ViewTabs {
            id: tabs
            anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: title.verticalCenter }
            visible: store.loaded
            c: win.look
            k: win.k
            tv: win.tv
            current: win.view
            options: [{ label: "Installed", count: store.installed.length }, { label: "Library", count: store.libraryError ? "–" : store.library.length }]
            onPicked: i => win.setView(i)
        }
        GameModeSwitch {
            anchors { right: parent.right; rightMargin: win.margin; verticalCenter: title.verticalCenter }
            visible: gameMode.available
            c: win.look
            k: win.k
            tv: win.tv
            mode: gameMode.mode
            active: gameMode.active
            busy: gameMode.busy
            room: win.width - win.margin - (tabs.x + tabs.width) - Math.round(16 * win.k)
            onToggled: gameMode.toggle()
        }

        GridView {
            id: grid
            readonly property int columns: Math.max(1, Math.floor((win.width - 2 * win.margin) / cellWidth))
            // A row or two of covers sit in the middle, as a console's home does
            readonly property int rows: Math.ceil(win.shown.length / columns)
            readonly property int room: win.height - title.y - title.height - anchors.bottomMargin
            anchors { top: title.bottom; bottom: parent.bottom; bottomMargin: Math.round(24 * win.k)
                      topMargin: Math.max(Math.round(28 * win.k), Math.round((room - rows * cellHeight) / 2)) }
            width: Math.min(win.shown.length, columns) * cellWidth
            x: Math.round((win.width - width) / 2)
            cellWidth: win.coverWidth + win.gap
            cellHeight: win.coverWidth * 1.5 + 54 + win.gap
            clip: true
            // Room inside the clip for the picked card, which grows 4 % and has its frame around it
            topMargin: 20
            bottomMargin: 20
            opacity: win.onPage ? 0 : 1        // not visible: false, which would take the keys from it
            focus: true
            keyNavigationWraps: false
            highlightFollowsCurrentItem: true
            model: win.shown
            onModelChanged: Qt.callLater(win.restore)
            // The touchpad as in every app (Library is many rows): Qt's own is slow and stops dead
            TouchScroll { view: grid }
            delegate: Item {
                required property var modelData
                required property int index
                width: grid.cellWidth; height: grid.cellHeight
                GameCard {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 8
                    c: win.look
                    game: modelData
                    coverWidth: win.coverWidth
                    current: index === grid.currentIndex
                    tv: win.tv
                    onClicked: { grid.currentIndex = index; win.keep(); grid.forceActiveFocus() }
                    onDoubleClicked: { grid.currentIndex = index; win.keep(); win.play() }
                }
            }
            // A held Enter's repeats aren't more starts (#4805)
            Keys.onReturnPressed: e => { if (!e.isAutoRepeat) win.enter() }
            Keys.onEnterPressed: e => { if (!e.isAutoRepeat) win.enter() }
            Keys.onEscapePressed: win.back()   // a floating window over the desktop, gone as a launcher is
            Keys.onSpacePressed: e => { if (!e.isAutoRepeat) win.enter() }
            // The arrows through move(), which keeps the view's picked game; Tab and ⇧Tab switch the view
            Keys.onLeftPressed: win.move("left")
            Keys.onRightPressed: win.move("right")
            Keys.onUpPressed: win.move("up")
            Keys.onDownPressed: win.move("down")
            Keys.onPressed: e => {
                if (e.modifiers & ~Qt.ShiftModifier || e.isAutoRepeat) return
                if (e.key === Qt.Key_M) gameMode.toggle()
                else if (e.key === Qt.Key_B) store.openBigPicture()
                else if (e.key === Qt.Key_I) win.turnPage()
                else return
                e.accepted = true
            }
            Keys.onTabPressed: win.setView((win.view + 1) % win.views.length)
            Keys.onBacktabPressed: win.setView((win.view + win.views.length - 1) % win.views.length)
        }

        // Over the covers, and takes their clicks, the toast above it
        MouseArea { anchors.fill: grid; visible: win.onPage; onClicked: win.back(); onWheel: w => w.accepted = true }
        GamePage {
            id: gamePage
            anchors { left: parent.left; right: parent.right; top: title.bottom; bottom: parent.bottom }
            visible: win.onPage
            c: win.look
            k: win.k
            tv: win.tv
            game: win.onPage ? win.picked : null
            busy: closeTimer.running || store.launching
            settings: gameSettings
            onSaid: (text, danger) => toast.show(text, { danger: danger })
            onWritten: grid.forceActiveFocus()
            onPlay: win.play()
            onProperties: win.properties()
            onBack: win.back()
            onBeside: step => win.beside(step)
        }

        Text {
            anchors.centerIn: parent
            visible: store.loaded && !win.shown.length
            width: Math.min(parent.width - 2 * win.margin, 520)
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            // An empty Installed with games in Steam's library points there
            text: win.view === 1 && store.libraryError
                  ? store.libraryError + ". Your installed games are in Installed."
                  : win.view === 0 && store.library.length
                  ? "Nothing installed yet: " + (win.tv ? "RB" : "Tab") + " shows your Steam library"
                  : "No games yet. Games you install, from Steam or as apps, show here."
            color: c.dim
            font { family: c.font; pixelSize: Theme.px(14 * win.k) }
        }

        AppToast { id: toast; c: win.look }
        // Two fingers to the right, and the mouse's back button: from the game's page to the covers, never out (#6210)
        AppMouseNav { canBack: win.onPage; onBack: if (canBack) win.back() }
    }

    // Where the window is, over a restart, a crash and a reload on save (#5906)
    GamesKeep { id: gamesKeep; win: win; grid: grid }
    // kit/app.sh's restart: not the user's own close, so all of the place comes back
    IpcHandler { target: "leave"; function quit(): void { gamesKeep.leave(); Qt.quit() } }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
