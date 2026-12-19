import QtQuick
import QtQuick.Window
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland

// Hyper Space straight into Quickshell (#5508): Hyprland's bind sends a global shortcut (hl.dsp.global, bindings.lua),
// which reaches here in a few ms, where a script and two `qs ipc` calls took 150–350 ms. Ask Claude opens at once;
// what the window has is gathered after it, and comes into the field as the offer a moment later (#5156):
//   1. the window's picture, taken from the window itself (toplevel capture, ScreencopyView), so the card over it
//      isn't in it, and held in memory;
//   2. send-capture --offer --gather reads the rest (selection, clipboard, Files' selection) and says whether the
//      window is one Claude never sees ("none": nothing is offered, the picture is dropped unsaved);
//   3. the picture saved as BMP (fast, unlike PNG's encoding on this thread) and turned into PNG by send-capture
//      --squeeze, which marks it in meta.json;
//   4. the offer, into the card only while it is still open: a close meanwhile isn't undone.
// A later press starts again (gen): an earlier one's steps that come late do nothing.
Item {
    id: hk
    required property var toast
    required property var panel

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/send-capture"
    property int gen: 0
    property string dir: ""          // the gathering's folder and token, once send-capture --gather has told
    property string token: ""
    property bool gathered: false    // send-capture --gather is done (dir "" when there's nothing to offer)
    property bool squeezing: false
    property bool sameWindow: false  // send-capture's window is the one the picture is of (review): else no picture

    width: 1; height: 1

    GlobalShortcut {
        appid: "nightdrive"; name: "askclaude"
        description: "Ask Claude: open it offering what the window has, or close it"
        onPressed: hk.press(true)
    }
    // Over the launcher or a menu, which have the keyboard: no window behind it to gather from
    GlobalShortcut {
        appid: "nightdrive"; name: "askclaude-plain"
        description: "Ask Claude: open or close it"
        onPressed: hk.press(false)
    }

    function press(offer) {
        gen++
        shotLoader.active = false
        // An earlier press's steps end here, whatever they were waiting for (review: a squeeze cut off left it stuck)
        gathered = false; squeezing = false; sameWindow = false; dir = ""; token = ""
        if (toast.asking) { toast.close(); return }
        if (!offer) { toast.reopen(); return }
        // The window under it, before anything else: Ask Claude's layer doesn't change which one is active. Its
        // address goes to send-capture, which gathers only if Hyprland's active window is still that one
        const win = Hyprland.activeToplevel
        toast.reopen()
        if (!win || !win.wayland) return
        shotLoader.target = win.wayland
        shotLoader.active = true
        // A process of its own for each press: a running one can't be started again (Sh), and an earlier one's answer
        // is dropped by its gen
        run(["--offer", "--gather", String(win.address)], gen, text => {
            // "DIR TOKEN same|other", or "none"
            const w = text.trim().split(" ")
            dir = w.length === 3 ? w[0] : ""
            token = w.length === 3 ? w[1] : ""
            sameWindow = w.length === 3 && w[2] === "same"
            gathered = true
            if (dir === "" || !sameWindow) shotLoader.active = false
            step()
        })
    }
    function run(args, g, done) {
        const proc = shComp.createObject(hk, { command: [script].concat(args) })
        proc.result.connect(text => {
            proc.destroy()
            if (g === hk.gen) done(text)
        })
        proc.running = true
    }
    Component { id: shComp; Sh {} }

    // Each step goes on once what it needs is there: the gathering, and the picture (or none coming)
    function step() {
        if (!gathered || squeezing) return
        if (dir === "") return                       // nothing to offer: a window left out, or none
        const view = shotLoader.item
        if (sameWindow && view && view.hasContent && token !== "") { save(view); return }
        if (!sameWindow || !view || view.failed) offer()   // no picture: offered without it
    }
    function save(view) {
        const g = gen, d = dir, t = token
        token = ""                                   // once
        squeezing = true
        const size = view.sourceSize
        const dpr = Screen.devicePixelRatio || 1
        const fail = () => { squeezing = false; shotLoader.active = false; offer() }
        // false at once when it can't (Ask Claude closed meanwhile, its window hidden): no callback comes then (review)
        const started = view.grabToImage(r => {
            if (g !== hk.gen) return
            if (!r || !r.saveToFile(d + "/window.bmp")) { fail(); return }
            run(["--squeeze", d, t], g, () => { squeezing = false; offer() })
        }, Qt.size(size.width / dpr, size.height / dpr))   // the grab's size is in logical px: the frame's own size
        if (!started) fail()
    }
    function offer() {
        shotLoader.active = false
        if (dir !== "" && toast.asking) panel.offer(dir)
        dir = ""
    }

    // The window's picture: one frame, from the window alone. Out of sight (it is drawn only into the grab), and made
    // anew for each press, so an earlier window's frame is never taken for this one's
    Loader {
        id: shotLoader
        property var target: null
        active: false
        sourceComponent: ScreencopyView {
            property bool failed: false
            // Small, but in the window's proportions: the grab scales it up to the window's size from the full frame,
            // and a square would letterbox it
            x: -100000; y: 0
            width: Math.max(1, Math.round(sourceSize.width / 32)); height: Math.max(1, Math.round(sourceSize.height / 32))
            live: false
            captureSource: shotLoader.target
            onHasContentChanged: if (hasContent) hk.step()
            onStopped: { failed = true; hk.step() }
        }
        // A window that couldn't be captured within a moment is offered without its picture
        Timer {
            running: shotLoader.active && !hk.squeezing
            interval: 1500
            onTriggered: { if (shotLoader.item) shotLoader.item.failed = true; hk.step() }
        }
    }
}
