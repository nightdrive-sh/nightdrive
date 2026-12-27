import QtQuick
import Quickshell
import Quickshell.Widgets
import "Emoji.js" as Emoji
import "kit/Scroll.js" as Scroll

// One notification as a card: the app's icon and name with the time (× while the mouse is over it), the title, the text,
// the notification's own picture on the right (a preview, e.g. a screenshot: small under the text), and the app's
// actions as buttons. A preview that is a file gets Copy image and Copy path buttons of its own (also in the menu), a
// temporary one (a screenshot to the clipboard) Save too, and a
// double click on it opens it in the image viewer.
// The popups (NotificationPopups.qml) and the notification menu (NotificationsMenu.qml) both draw these, so a
// notification looks the same in both.
// row = a history row from Notifs.qml; n = the live Notification while it's shown as a popup (its actions, updates), else null.
Rectangle {
    id: card

    // --- Tunables ---
    readonly property int iconSize: 18         // the app's icon
    readonly property int imageSize: 40        // the notification's own picture
    readonly property int previewHeight: 220   // at most: a preview picture under the text (row.preview: screenshots)

    property var row: ({})
    property var n: null
    property alias footer: footerSlot.data
    // Actions the sender offers only while its whole text shows (hint x-nightdrive-whole: their ids, comma-separated):
    // Claude's Allow answers for the whole command (hypr/scripts/claude-notify), so it goes when the text is cut here.
    // Such a text is shown as it is, without the <…> taken out below, which could hide part of a command.
    readonly property var whole: String(((n && n.hints) || {})["x-nightdrive-whole"] || "").split(",").filter(s => s)
    readonly property var actions: n ? Notifs.buttons(n).filter(a => !(bodyText.truncated && whole.includes(a.identifier))) : []
    // The preview's file (file:// URI and path), "" when there's none. Only a picture by its name: the path is the
    // sender's, and a double click hands it to xdg-open, which would open a script or a page as readily.
    readonly property string fileUri: {
        const i = row.preview ? row.image || "" : ""
        const uri = i.startsWith("/") ? "file://" + i : i.startsWith("file://") ? i : ""
        return /\.(png|jpe?g|webp|gif|avif|heic|bmp|tiff?)$/i.test(uri) ? uri : ""
    }
    readonly property string filePath: fileUri ? decodeURIComponent(fileUri.slice(7)) : ""
    // A preview in the runtime dir is only a temporary file (a screenshot to the clipboard: hypr/scripts/screenshot), gone
    // at logout: Save keeps a copy in Downloads
    readonly property bool temporary: filePath !== "" && filePath.startsWith(Quickshell.env("XDG_RUNTIME_DIR") + "/")
    // The buttons: the preview's own first (Save, the copies), then the app's actions
    // Later last (#4490): the notification kept as a quick task, to open the very thing again from the sessions bar or
    // Tasks' Quick tasks; in the menu too, for one already gone by
    readonly property var buttons: (temporary ? [{ text: "Save", done: "Saved", save: true }] : [])
        .concat(filePath ? [{ text: "Copy image", copy: "image" }, { text: "Copy path", copy: "path" }] : [])
        .concat(actions.map(a => ({ text: a.text, action: a })))
        .concat(Notifs.canLater(row) ? [{ text: "Later", later: true }] : [])
    readonly property bool hovered: hover.hovered || shotDrag.active || dragging   // a drag of the preview keeps a popup up too
    readonly property bool dragging: DragOut.active && DragOut.from(shot)   // the preview is being dragged out (the menu lets the drop through)
    signal activated()                         // click: open
    signal dropped()                           // the dragged preview landed somewhere
    signal viewed()                            // the preview was opened in the image viewer (double click)
    signal dismissed()                         // ×, right click or a two-finger swipe to the right

    // Keyboard navigation in the menu (shell.qml: ⌘Esc or ⌘⇧Space, ↑ ↓ j k): the card is a row the menu selects, and
    // h l or Tab pick its buttons (navSide), -1 = the card itself. ⏎ presses the picked button, or opens the app as a
    // click does. The popups take no keys, so only the menu's cards are ever selected (#5391).
    property bool navSelected: false
    property int navButton: -1
    function navActivate() {
        const b = navButton >= 0 ? btnRep.itemAt(navButton) : null
        if (b) b.press(); else card.activated()
    }
    // d: +1 the next button (after the last, back to the card), -1 the one before; false when the card has none
    function navSide(d) {
        const n = card.buttons.length
        if (n === 0) return false
        navButton = ((navButton + 1 + d) % (n + 1) + n + 1) % (n + 1) - 1
        return true
    }
    onNavSelectedChanged: navButton = -1
    // The buttons changed (the app closed it: its actions went): the picked place may be another button now, so ⏎
    // would press that one. Back to the card
    onButtonsChanged: navButton = -1
    // What shell.qml's IPC navkey reports as the selected row (tests, scripts)
    readonly property string label: (row.summary || row.app || "Notification") + (navButton >= 0 && buttons[navButton] ? " › " + buttons[navButton].text : "")

    // The popups slide the card in with these (NotificationPopups.qml); the swipe adds its own offset and fade
    property real enterX: 0
    property real appear: 1
    property real swipeX: 0
    readonly property real swipeFade: Math.max(0, Math.min(1, swipeX / width))

    width: 300
    height: body.implicitHeight + 28
    radius: 4                                  // the same as the windows' corners (decoration.rounding in hypr/appearance.lua)
    // Selected with the keys: the menu rows' violet edge (MenuRow.qml), brighter while the card itself is picked
    border { width: navSelected ? (navButton < 0 ? 2 : 1) : 0; color: Theme.primary }
    opacity: appear * (1 - swipeFade)
    transform: Translate { x: card.enterX + card.swipeX }

    // Clear in the notification menu (sweep()): the card slides a little to the right and fades out. swept() when gone.
    signal swept()
    function sweep(delay) {
        sweeper.delay = delay
        sweeper.start()
    }
    SequentialAnimation {
        id: sweeper

        // --- Tunables ---
        readonly property int duration: 220    // ms
        readonly property real distance: 40    // px

        property int delay: 0
        PauseAnimation { duration: sweeper.delay }
        ParallelAnimation {
            NumberAnimation { target: card; property: "swipeX"; to: sweeper.distance; duration: sweeper.duration; easing.type: Easing.OutCubic }
            NumberAnimation { target: card; property: "appear"; to: 0; duration: sweeper.duration; easing.type: Easing.OutCubic }
        }
        ScriptAction { script: card.swept() }
    }

    HoverHandler { id: hover }

    // Two-finger swipe to the right dismisses: the card follows the fingers and goes as soon as it's past swipeDistance
    // of its width, carrying on at the swipe's speed. A fast swipe that lifts earlier goes too, else it springs back.
    // Left doesn't move it.
    // Vertical scrolling isn't taken (orientation), so the notification menu's list still scrolls over the cards.
    WheelHandler {
        id: swipe

        // --- Tunables ---
        readonly property real touchScale: Scroll.TUNING.touchScale   // a finger's distance as the lists scroll it
        property real swipeDistance: 0.17      // of the card's width
        property real flickSpeed: 900          // px/s to the right on release
        property real direction: -1            // natural_scroll = false: fingers to the right give a negative delta
        property real minOutSpeed: 400         // px/s: the slowest start when it goes
        property real outAccel: 6000           // px/s²: then it speeds up

        property var samples: []               // [time ms, dx] of the last 100 ms
        property double lastT: 0
        target: null
        acceptedDevices: PointerDevice.TouchPad
        orientation: Qt.Horizontal

        // The swipe's speed (px/s) at its last event; fingers that stopped before lifting give 0
        function speedNow() {
            if (samples.length === 0 || Date.now() - lastT > 60) return 0
            const span = Math.max(lastT - samples[0][0], 16)
            return samples.reduce((a, s) => a + s[1], 0) / span * 1000
        }
        function release() {
            const v = speedNow()
            samples = []
            if (v > flickSpeed && card.swipeX > 0) leave(v)
            else back.start()
        }
        function leave(v) {
            idle.stop()
            samples = []
            out.speed = Math.max(v, minOutSpeed)
            out.start()
        }

        onWheel: e => {
            if (out.running) return
            if (e.phase === Qt.ScrollEnd) { idle.stop(); release(); return }
            const raw = e.pixelDelta.x !== 0 ? e.pixelDelta.x * touchScale : e.angleDelta.x / 120 * 52
            const dx = raw * direction
            if (dx === 0) return
            back.stop()
            card.swipeX = Math.max(0, card.swipeX + dx)
            const now = Date.now()
            samples = samples.filter(s => now - s[0] <= 100).concat([[now, dx]])
            lastT = now
            if (card.swipeX > card.width * swipeDistance) { leave(speedNow()); return }
            idle.restart()                     // in case no ScrollEnd arrives: a pause counts as a release
        }
    }
    Timer { id: idle; interval: 100; onTriggered: swipe.release() }
    // Leaves at the swipe's own speed, so the card doesn't hitch when the fingers lift
    FrameAnimation {
        id: out
        property real speed: 0
        onTriggered: {
            const dt = Math.min(frameTime, 0.05)
            speed += swipe.outAccel * dt
            card.swipeX += speed * dt
            if (card.swipeX >= card.width + 20) { stop(); card.dismissed() }
        }
    }
    NumberAnimation { id: back; target: card; property: "swipeX"; to: 0; duration: 220; easing.type: Easing.OutBack }
    MouseArea {
        id: area
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: Qt.PointingHandCursor
        onClicked: mouse => mouse.button === Qt.RightButton ? card.dismissed() : card.activated()
    }

    Column {
        id: body
        anchors { top: parent.top; left: parent.left; right: parent.right; topMargin: 14; leftMargin: 17; rightMargin: 17 }
        spacing: 0

        // App: icon, name, time (× while the mouse is over the card)
        Item {
            width: parent.width
            height: card.iconSize
            AppIcon {
                id: appIcon
                width: card.iconSize; height: card.iconSize
                anchors.verticalCenter: parent.verticalCenter
                readonly property string glyph: (card.row.icon || "").startsWith("lucide:") ? card.row.icon.slice(7) : ""
                name: glyph ? "" : card.row.icon || ""
                sourceSize: Qt.size(card.iconSize * 2, card.iconSize * 2)
                visible: status === Image.Ready
            }
            Text {      // a Lucide glyph as the icon (app_icon lucide:<name>, e.g. screenshots), or no icon anywhere: a bell
                anchors.centerIn: appIcon
                visible: !appIcon.visible
                text: Icons.g(appIcon.glyph || "bell")
                color: Theme.dim
                font { family: Icons.family; pixelSize: card.iconSize - 4 }
            }
            Text {
                anchors { left: appIcon.right; leftMargin: 8; right: corner.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: (card.row.app || "Notification").toUpperCase()
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.caption; letterSpacing: 1 }   // 11 as the time (#3977)
            }
            Text {
                id: corner
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                text: card.hovered ? Icons.g("x") : Notifs.ago(card.row.time)
                color: closeArea.containsMouse ? Theme.accent : Theme.dim
                // The time 11 (#3977): at 10 it read too small beside the 13 px text, 12 too big beside the app's name
                font { family: card.hovered ? Icons.family : Theme.font
                       pixelSize: card.hovered ? 14 : Theme.size.caption }
                MouseArea {
                    id: closeArea
                    anchors { fill: parent; margins: -8 }
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: card.dismissed()
                }
            }
        }

        Item { width: 1; height: 8 }

        // Title and text, the notification's picture on the right
        Item {
            width: parent.width
            height: Math.max(texts.implicitHeight, pic.visible ? card.imageSize : 0)
            Column {
                id: texts
                anchors { left: parent.left; right: pic.visible ? pic.left : parent.right; rightMargin: pic.visible ? 12 : 0 }
                spacing: 3
                Text {
                    width: parent.width
                    visible: text !== ""
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    // :thumbsup: as 👍 (Slack's web notifications send the names)
                    text: Emoji.replace(card.n ? card.n.summary : card.row.summary)
                    color: Theme.title
                    font { family: Theme.font; pixelSize: Theme.size.text; weight: Theme.weight.demibold }   // a step over the text (#3977); was 9.25 pt (12.3 px), small in Inter
                }
                Text {
                    id: bodyText
                    width: parent.width
                    visible: text !== ""
                    wrapMode: Text.Wrap
                    maximumLineCount: 6
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    readonly property string raw: Emoji.replace(card.n ? Notifs.bodyOf(card.n) : card.row.body)
                    text: card.whole.length ? raw : raw.replace(/<[^>]*>/g, "")
                    color: Theme.muted
                    font { family: Theme.font; pixelSize: Theme.size.body }   // was 8.875 pt (11.8 px), small in Inter
                }
            }
            ClippingRectangle {
                id: pic
                visible: !card.row.preview && picImg.status === Image.Ready
                anchors { right: parent.right; top: parent.top }
                width: card.imageSize; height: card.imageSize
                radius: 8
                color: "transparent"
                Image {
                    id: picImg
                    autoTransform: true
                    anchors.fill: parent
                    source: card.row.image || ""
                    sourceSize: Qt.size(card.imageSize * 2, card.imageSize * 2)
                    fillMode: Image.PreserveAspectCrop
                }
            }
        }

        // A level (hint value: the battery's charge) as a meter under the text, red on a critical one
        Item { width: 1; height: meter.visible ? 10 : 0 }
        Rectangle {
            id: meter
            visible: card.row.value >= 0
            width: parent.width; height: visible ? 4 : 0
            radius: 2
            color: Theme.border
            Rectangle {
                width: Math.max(height, parent.width * card.row.value / 100)
                height: parent.height; radius: 2
                color: card.row.critical ? Theme.danger : Theme.accent
            }
        }

        // A preview picture (a screenshot) under the text, as wide as the card; a tall one at most previewHeight high and
        // narrower then (the whole picture always shows)
        Item { width: 1; height: shot.visible ? 10 : 0 }
        Item {
            id: shot
            readonly property real ar: shotImg.implicitWidth > 0 ? shotImg.implicitHeight / shotImg.implicitWidth : 0
            visible: !!card.row.preview && shotImg.status === Image.Ready && ar > 0
            width: parent.width
            height: visible ? Math.min(card.previewHeight, width * ar) : 0
            // Draggable as a file (text/uri-list): dropped on a terminal it's the file's path (Claude Code attaches
            // it as a picture), on a file manager or a browser the file. A click still opens the notification.
            // The drag runs from DragOut.qml, which outlives this card (#3020).
            property var icon: null   // the picture under the pointer (grabIcon's result, kept so its url stays valid)
            DragHandler {
                id: shotDrag; target: null; enabled: card.fileUri !== ""
                onActiveChanged: active
                    ? DragOut.start(shot, { "text/uri-list": card.fileUri, "text/plain": card.filePath }, shot.icon ? shot.icon.url : "")
                    : DragOut.release(shot)
            }
            Connections {
                target: DragOut
                function onFinished(action) { if (DragOut.from(shot) && action !== Qt.IgnoreAction) card.dropped() }
            }
            // A double click opens the file in the image viewer (xdg-open: Loupe). The press doesn't reach the card's
            // MouseArea here, so a single click opens the notification from here, once the double click's time is over.
            TapHandler {
                enabled: card.fileUri !== ""
                onTapped: (point, button) => {
                    if (tapCount === 2 && shotImg.status === Image.Ready) {   // and Qt read it as a picture
                        previewClick.stop()
                        Quickshell.execDetached(AppEnv.of(["xdg-open", card.filePath]))
                        card.viewed()
                    } else previewClick.restart()
                }
            }
            Timer { id: previewClick; interval: Qt.styleHints.mouseDoubleClickInterval; onTriggered: card.activated() }
            // The picture under the pointer while dragging: a small copy of the preview
            function grabIcon() {
                if (shotImg.status !== Image.Ready || shotClip.width <= 0) return
                const sc = Math.min(1, 160 / shotClip.width)
                shotClip.grabToImage(r => shot.icon = r, Qt.size(shotClip.width * sc, shotClip.height * sc))
            }
            ClippingRectangle {
                id: shotClip
                // Grabbed once the clip has its size, not on the preview's own height: that comes first, while the
                // clip's width (bound to it) is still 0, and the grab was skipped (the popup's preview had no icon).
                // callLater: one grab for a width and height that change together.
                onWidthChanged: Qt.callLater(shot.grabIcon)
                onHeightChanged: Qt.callLater(shot.grabIcon)
                width: Math.min(parent.width, parent.height / Math.max(shot.ar, 0.001)); height: parent.height
                radius: 6
                color: "transparent"
                border { width: 1; color: Qt.rgba(1, 1, 1, 0.08) }
                Image {
                    id: shotImg
                    // A phone's photo is stored sideways, its turn in EXIF: Qt applies it only when asked
                    autoTransform: true
                    anchors.fill: parent
                    source: card.row.preview ? card.row.image : ""
                    sourceSize.width: 600
                    asynchronous: true
                    onStatusChanged: Qt.callLater(shot.grabIcon)
                }
            }
        }

        // The preview's copy buttons and the app's other actions
        Item { width: 1; height: card.buttons.length ? 10 : 0 }
        // A Flow: the buttons that don't fit (a preview's two and the app's own) go on a second line
        Flow {
            width: parent.width
            visible: card.buttons.length > 0
            spacing: 8
            Repeater {
                id: btnRep
                model: card.buttons
                Rectangle {
                    id: btn
                    required property var modelData
                    required property int index
                    readonly property bool lit: btnArea.containsMouse || picked
                    readonly property bool picked: card.navSelected && card.navButton === index
                    property bool copied: false        // "Copied" (or "Saved") for a moment after a copy button
                    property bool failed: false        // "Failed": the save copied nothing
                    // Text only, no glyphs: the apps' actions come as bare labels, so every button looks the same.
                    // The label's width also while it says "Copied"
                    width: label.advanceWidth + 20; height: 26
                    TextMetrics { id: label; font: btnText.font; text: btn.modelData.text }
                    radius: 7
                    color: lit ? Theme.sel : Qt.rgba(1, 1, 1, 0.06)
                    border { width: picked ? 1 : 0; color: Theme.primary }
                    Text {
                        id: btnText
                        anchors.centerIn: parent
                        text: btn.failed ? "Failed" : btn.copied ? btn.modelData.done || "Copied" : btn.modelData.text
                        color: btn.lit ? Theme.accent : Theme.text
                        // The apps' buttons' size and weight (AppButton): 11 read small next to the 13 px text (#3977)
                        font { family: Theme.font; pixelSize: Theme.size.small; weight: Theme.weight.medium }
                    }
                    MouseArea {
                        id: btnArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: btn.press()
                    }
                    // A click, or ⏎ on it picked with the keys (card.navActivate).
                    // invoke() itself closes a notification that isn't resident, and its popup and this card go with it
                    // at once: nothing here may be read after it. The history row goes too: an app's own action
                    // (Delete, Archive, Allow) finishes the notification, unlike a click on the card, which keeps
                    // the row to come back to (a screenshot). A resident one stays: the app closes it when it's done.
                    function press() {
                        if (btn.modelData.later) { Notifs.later(card.row); return }     // the card goes with it
                        if (btn.modelData.action) {
                            const uid = card.row.uid
                            const resident = card.n && card.n.resident
                            btn.modelData.action.invoke()
                            if (!resident) Notifs.forget(uid)
                            return
                        }
                        if (btn.modelData.save) { saver.running = true; return }
                        // Copy image: wl-copy finds the type from the bytes (Ferry's photos are JPEG, not PNG)
                        Quickshell.execDetached(btn.modelData.copy === "image"
                            ? ["sh", "-c", 'wl-copy < "$1"', "sh", card.filePath]
                            : ["wl-copy", "--", card.filePath])
                        btn.copied = true
                        copiedTimer.restart()
                    }
                    // Save: named by when it was taken (the file's time), with the file's own extension. A file of
                    // that name already the same is this one saved before (a second click adds none); another one
                    // (two screenshots in one second) gets -2, -3 … "Saved" only once the copy is there.
                    Sh {
                        id: saver
                        environment: ({ SAVE_FILE: card.filePath })   // not in the script: a path is no shell code
                        // No exit in it: Sh reads the status from a line after the script, which an exit would skip
                        script: `f=$SAVE_FILE
                            if d=$(xdg-user-dir DOWNLOAD) && mkdir -p "$d" \\
                                && base="$d/Screenshot_$(date -r "$f" +%Y-%m-%d_%H-%M-%S)"; then
                                name=\${f##*/}; ext=png
                                case $name in *.*) ext=$(printf %s "\${name##*.}" | tr A-Z a-z) ;; esac
                                out=$base.$ext; i=2; same=
                                while [ -e "$out" ]; do
                                    if cmp -s "$f" "$out"; then same=1; break; fi
                                    out=$base-$i.$ext; i=$((i + 1))
                                done
                                [ -n "$same" ] || { cp -n -- "$f" "$out" && [ -s "$out" ]; }
                            else false; fi`
                        onResult: {
                            btn.failed = exitCode !== 0
                            btn.copied = !btn.failed
                            copiedTimer.restart()
                        }
                    }
                    Timer { id: copiedTimer; interval: 1500; onTriggered: { btn.copied = false; btn.failed = false } }
                }
            }
        }

        // A line of the stack's own under the card (NotificationStack.qml: "+3 more")
        Item { width: 1; height: footerSlot.childrenRect.height > 0 ? 10 : 0 }
        Item { id: footerSlot; width: parent.width; height: childrenRect.height }
    }
}
