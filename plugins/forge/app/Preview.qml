import QtQuick
import Quickshell.Wayland
import qs
import qs.kit

// The model alone, full screen (#4846): what a page's bed shows (a print's page, a template being designed), without the
// bed or brim, on the colour of the bed, to see its shape from any side. Over the whole window, which goes full screen
// with it when it is the one in use. A drag or the arrows turn it, the wheel zooms, w a s d fly (q e down and up, ⇧
// faster), 0 or a double click looks at it all again; Esc or f go back to the page as it was. The page's own view is left as it was:
// this one is a second view (Stage, bare) bound to the same model, so a change Claude makes meanwhile shows here too.
Item {
    id: preview
    required property QtObject c
    property var source: null               // the page's Stage
    signal closed()
    visible: source !== null

    property Item returnTo: null            // what had the keys: they go back there
    property var madeFull: null             // the window's toplevel, when this made it full screen
    // Keys held: w a s d q e and the arrows, each moving or turning the eye for as long as it is down
    property var held: ({})
    readonly property bool flying: Object.keys(held).length > 0

    function open(stage) {
        returnTo = Window.activeFocusItem
        keys.closing = false
        source = stage
        held = ({})
        keys.forceActiveFocus()
        Qt.callLater(view.reset)
        // Only the window in use: a test instance's keys come without its focus, and must leave the desktop alone
        const t = ToplevelManager.activeToplevel
        if (Window.active && t && t.title === Window.window.title && !t.fullscreen) { t.fullscreen = true; madeFull = t }
    }
    // keep: the keys went elsewhere (a panel, ⌘B, Forge opened on another print), so they stay there
    function close(keep) {
        if (!source) return
        source = null
        held = ({})
        if (madeFull) { madeFull.fullscreen = false; madeFull = null }
        if (returnTo && !keep) returnTo.forceActiveFocus()
        returnTo = null
        closed()
    }
    // Whatever takes the keys from it closes it: else they would act on the page hidden under it (d trashes)
    function lost() {
        const f = Window.activeFocusItem
        for (let i = f; i; i = i.parent) if (i === preview) return
        if (f) close(true)          // none: the window itself went out of use, and the keys come back with it
    }
    // The page it came from went away (its print to the trash, another template): nothing to show
    Connections { target: preview.source; function onVisibleChanged() { if (!preview.source.visible) preview.close() } }

    Rectangle { anchors.fill: parent; color: preview.c.raised }      // the bed's colour, without the bed
    // Clicks stop here: the 3D view's handlers grab only passively, and the press would go on to the page under it
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }
    Stage {
        id: view
        anchors.fill: parent
        c: preview.c
        bare: true
        steady: true
        mesh: preview.source ? preview.source.mesh : ""
        size: preview.source ? preview.source.size : [0, 0, 0]
        layout: preview.source ? preview.source.layout : null
    }

    // The eye's flight, a frame at a time while a key is held: the model's own size a second, so a tag and a box both pass
    // by at a pace that can be followed; the arrows turn it 90° a second
    function move(h, seconds) {
        const step = view.reach * 1.4 * seconds * (h.fast ? 3 : 1), turn = 90 * seconds * (h.fast ? 2 : 1)
        const v = k => h[k] ? 1 : 0
        view.fly((v("w") - v("s")) * step, (v("d") - v("a")) * step, (v("e") - v("q")) * step)
        view.turn((v("left") - v("right")) * turn, (v("up") - v("down")) * turn)
    }
    FrameAnimation {
        running: preview.visible && preview.flying
        onTriggered: preview.move(preview.held, frameTime)
    }

    Item {
        id: keys
        anchors.fill: parent
        property bool closing: false
        readonly property var arrows: ({ [Qt.Key_Left]: "left", [Qt.Key_Right]: "right", [Qt.Key_Up]: "up", [Qt.Key_Down]: "down" })
        function flyKey(e) {
            const t = e.text.toLowerCase()
            return t.length === 1 && "wasdqe".indexOf(t) >= 0 ? t : arrows[e.key] || ""
        }
        function hold(k, on) {
            const h = Object.assign({}, preview.held)
            if (on) h[k] = true; else delete h[k]
            preview.held = h
        }
        Keys.onPressed: e => {
            const k = flyKey(e)
            e.accepted = true
            // A tap is a step of its own (a tenth of a second's), however short it is
            if (k) { if (!e.isAutoRepeat) { hold(k, true); preview.move({ [k]: true, fast: preview.held.fast }, 0.1) } }
            else if (e.key === Qt.Key_Shift) hold("fast", true)
            // Closed as it is let go: a held Esc's repeats would go on to the page and leave it too
            // (the f that opened it is let go here too: only one pressed here closes it)
            else if (e.key === Qt.Key_Escape || e.text === "f") { if (!e.isAutoRepeat) closing = true }
            else if (e.text === "0") view.reset()
            else e.accepted = false
        }
        Keys.onReleased: e => {
            if (e.isAutoRepeat) return
            if ((e.key === Qt.Key_Escape || e.text === "f") && closing) { e.accepted = true; closing = false; preview.close(false); return }
            const k = flyKey(e)
            // A letter let go with ⇧ held comes upper case: either case lets it go
            if (k) hold(k, false)
            else if (e.key === Qt.Key_Shift) hold("fast", false)
        }
        // A key let go in another window never comes here: nothing flies on by itself
        onActiveFocusChanged: if (!activeFocus) { preview.held = ({}); if (preview.visible) Qt.callLater(preview.lost) }
    }

    AppIconButton {
        anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 14
        c: preview.c
        glyph: "minimize"; glyphSize: 18; tip: "Back to the page"; keys: "Esc"; tipAlign: "right"
        onClicked: preview.close(false)
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 18
        text: "drag or arrows to turn  ·  scroll to zoom  ·  w a s d to move, q e down and up  ·  0 all of it  ·  Esc back"
        font.family: preview.c.font; font.pixelSize: Theme.size.small
        color: preview.c.faint
    }
}
