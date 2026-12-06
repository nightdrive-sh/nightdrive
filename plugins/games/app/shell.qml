import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Games, Nightdrive's window for the games on this computer (#3530): their covers in a grid, Enter (or the
// controller's A) plays the picked one. The list and the starting are the core's (hypr/scripts/games, through
// Store.qml); a card is GameCard.qml. The controller's Xbox button opens it in the controller's mode (`games tv`: its
// hints, A and B), and hypr/scripts/gamepad-home sends the controller's moves here over IPC (pad) while it shows.
// Once a game starts the window closes, so the game has the screen and the controller.
// Two views (#4453): Installed, what plays now (and what Steam downloads), where it opens, and Library, every game you
// own in Steam too, the uninstalled ones dimmed; A on one of those opens Steam's install dialog. Tab, or LB and RB,
// switch them (ViewTabs.qml), and each keeps its own picked game.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Games"
        implicitWidth: 1240     // as hyprland.lua's rule, which floats it in the middle
        implicitHeight: 800
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c }
        readonly property QtObject look: c
        Store {
            id: store
            onStarted: (name, running, installing) => {
                toast.show(installing ? "Opening Steam's install dialog for " + name + "…"
                                      : (running ? "Switching to " : "Starting ") + name + "…")
                closeTimer.restart()
            }
            onErrorChanged: if (error !== "") toast.show(error, { danger: true })
        }
        // A moment for the toast, then away: the game's window comes up in the window's place
        Timer { id: closeTimer; interval: 900; onTriggered: Qt.quit() }

        property bool tv: false                        // the controller's mode (`games tv`): its hints, A and B
        // Sizes follow the window: the kit's own in the floating window (1240 wide), up to 1.8 times that full screen
        // (⌘⇧F), where the covers, the title and the hints are seen from further away
        readonly property real k: Math.max(1, Math.min(1.8, width / 1240))
        readonly property int coverWidth: Math.round(170 * k)
        readonly property int gap: Math.round(32 * k)
        readonly property int margin: Math.round(36 * k)
        readonly property var views: ["Installed", "Library"]
        property int view: 0                           // opens in Installed, as the window was before Library came
        readonly property var shown: view === 0 ? store.installed : store.library
        readonly property var picked: shown[grid.currentIndex] || null
        readonly property bool pickedOwned: picked !== null && picked.state === "library"   // A installs it
        // Each view's picked game, by its id (and its place, should it go): kept on the user's moves only, as a new
        // list (every 5 s while Steam downloads) or the other view's resets the grid to its first card
        property var kept: [{ id: "", index: 0 }, { id: "", index: 0 }]

        function play() {
            const g = picked
            if (!g || closeTimer.running) return
            store.launch(g)
        }
        function move(dir) {
            if (!shown.length) return
            if (dir === "left") grid.moveCurrentIndexLeft()
            else if (dir === "right") grid.moveCurrentIndexRight()
            else if (dir === "up") grid.moveCurrentIndexUp()
            else if (dir === "down") grid.moveCurrentIndexDown()
            keep()
        }
        function keep() {
            const g = shown[grid.currentIndex]
            kept[view] = { id: g ? g.id : "", index: grid.currentIndex }
        }
        function restore() {
            if (!shown.length) return
            const k = kept[view]
            let i = shown.findIndex(g => g.id === k.id)
            if (i < 0) i = Math.max(0, Math.min(k.index, shown.length - 1))
            grid.currentIndex = i
            grid.positionViewAtIndex(i, GridView.Contain)
        }
        function setView(v) {
            v = Math.max(0, Math.min(views.length - 1, v))
            if (v === view) return
            keep()
            view = v
            restore()
            grid.forceActiveFocus()
        }

        IpcHandler {
            target: "games"
            // `games tv`: the controller's mode, bigger and with its hints
            function tv(on: bool): void { win.tv = on; grid.forceActiveFocus() }
            // The controller (gamepad-home): up, down, left, right, a, b, lb, rb (the views). "ok"
            function pad(button: string): string {
                if (button === "a") win.play()
                else if (button === "b") Qt.quit()
                else if (button === "lb") win.setView(win.view - 1)
                else if (button === "rb") win.setView(win.view + 1)
                else win.move(button)
                return "ok"
            }
        }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

        // The picked game's wide picture behind everything, faint, fading into the window's colour at the foot; a game
        // without one (a game of your own with only X-Nightdrive-Cover) has its cover there, cropped to the width
        Image {
            id: hero
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: parent.height * 0.7
            readonly property string path: win.picked ? win.picked.hero || win.picked.cover || "" : ""
            source: path ? "file://" + path : ""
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
            pixelSize: Math.round(19 * win.k)     // the wordmark, Tasks' 19 (#3977), growing with the window; not the UI font's scale
            anchors { left: parent.left; top: parent.top; leftMargin: win.margin; topMargin: Math.round(22 * win.k) }
        }
        ViewTabs {
            anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: title.verticalCenter }
            visible: store.loaded
            c: win.look
            k: win.k
            tv: win.tv
            current: win.view
            options: [{ label: "Installed", count: store.installed.length }, { label: "Library", count: store.library.length }]
            onPicked: i => win.setView(i)
        }

        GridView {
            id: grid
            readonly property int columns: Math.max(1, Math.floor((win.width - 2 * win.margin) / cellWidth))
            // A row or two of covers sit in the middle, as a console's home does
            readonly property int rows: Math.ceil(win.shown.length / columns)
            readonly property int room: hints.y - title.y - title.height - 16
            anchors { top: title.bottom; bottom: hints.top; bottomMargin: 16
                      topMargin: Math.max(Math.round(28 * win.k), Math.round((room - rows * cellHeight) / 2)) }
            width: Math.min(win.shown.length, columns) * cellWidth
            x: Math.round((win.width - width) / 2)
            cellWidth: win.coverWidth + win.gap
            cellHeight: win.coverWidth * 1.5 + 54 + win.gap
            clip: true
            // Room inside the clip for the picked card, which grows 4 % and has its frame around it
            topMargin: 20
            bottomMargin: 20
            focus: true
            keyNavigationWraps: false
            highlightFollowsCurrentItem: true
            model: win.shown
            onModelChanged: Qt.callLater(win.restore)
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
                    onClicked: { grid.currentIndex = index; win.keep(); grid.forceActiveFocus() }
                    onDoubleClicked: { grid.currentIndex = index; win.keep(); win.play() }
                }
            }
            Keys.onReturnPressed: win.play()
            Keys.onEnterPressed: win.play()
            Keys.onEscapePressed: Qt.quit()   // a floating window over the desktop, gone as a launcher is
            Keys.onSpacePressed: win.play()
            // The arrows through move(), which keeps the view's picked game; Tab and ⇧Tab switch the view
            Keys.onLeftPressed: win.move("left")
            Keys.onRightPressed: win.move("right")
            Keys.onUpPressed: win.move("up")
            Keys.onDownPressed: win.move("down")
            Keys.onTabPressed: win.setView((win.view + 1) % win.views.length)
            Keys.onBacktabPressed: win.setView((win.view + win.views.length - 1) % win.views.length)
        }

        Text {
            anchors.centerIn: parent
            visible: store.loaded && !win.shown.length
            width: Math.min(parent.width - 2 * win.margin, 520)
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            // An empty Installed with games in Steam's library points there
            text: win.view === 0 && store.library.length
                  ? "Nothing installed yet: " + (win.tv ? "RB" : "Tab") + " shows your Steam library"
                  : "No games yet. Games you install, from Steam or as apps, show here."
            color: c.dim
            font { family: c.font; pixelSize: Theme.px(14 * win.k) }
        }

        // What the keys do: the controller's in its mode, else the keyboard's
        Row {
            id: hints
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Math.round(18 * win.k) }
            spacing: Math.round(24 * win.k)
            Repeater {
                model: win.tv ? [["A", win.pickedOwned ? "Install" : "Play"], ["B", "Close"], ["↑ ↓ ← →", "Move"],
                                 ["LB RB", "Installed · Library"]]
                              : [["⏎", win.pickedOwned ? "Install" : "Play"], ["↑ ↓ ← →", "Move"],
                                 ["Tab", "Installed · Library"], ["Esc", "Close"]]
                Row {
                    required property var modelData
                    spacing: 8
                    KeyCap { c: win.look; keys: modelData[0]; capSize: Math.round(22 * win.k); anchors.verticalCenter: parent.verticalCenter }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData[1]
                        color: c.dim
                        font { family: c.font; pixelSize: Theme.px(12 * win.k) }
                    }
                }
            }
        }

        AppToast { id: toast; c: win.look }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
