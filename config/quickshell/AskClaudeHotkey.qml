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
        gathered = false; dir = ""; token = ""
        if (toast.asking) { toast.close(); return }
        if (!offer) { toast.reopen(); return }
        // The window under it, before anything else: Ask Claude's layer doesn't change which one is active
        const target = ToplevelManager.activeToplevel
        toast.reopen()
        if (!target) return
        shotLoader.target = target
        shotLoader.active = true
        gather.gen = gen
        if (gather.running) gather.running = false
        Qt.callLater(() => { if (gather.gen === hk.gen) gather.running = true })
    }

    // Each step goes on once what it needs is there: the gathering, and the picture (or none coming)
    function step() {
        if (!gathered || squeezing) return
        if (dir === "") return                       // nothing to offer: a window left out, or none
        const view = shotLoader.item
        if (view && view.hasContent && token !== "") { save(view); return }
        if (!view || view.failed) offer()            // no picture: offered without it
    }
    function save(view) {
        const g = gen, d = dir, t = token
        token = ""                                   // once
        squeezing = true
        const size = view.sourceSize
        const dpr = Screen.devicePixelRatio || 1
        view.grabToImage(r => {
            if (g !== hk.gen) return
            if (!r || !r.saveToFile(d + "/window.bmp")) { squeezing = false; shotLoader.active = false; hk.offer(); return }
            squeeze.gen = g
            squeeze.command = [hk.script, "--squeeze", d, t]
            squeeze.running = true
        }, Qt.size(size.width / dpr, size.height / dpr))   // the grab's size is in logical px: the frame's own size
    }
    function offer() {
        shotLoader.active = false
        if (dir !== "" && toast.asking) panel.offer(dir)
        dir = ""
    }

    // Its answer once its output is all read (Sh): a process's exit can come before that
    Sh {
        id: gather
        property int gen: 0
        command: [hk.script, "--offer", "--gather"]
        onResult: text => {
            if (gen !== hk.gen) return
            // "DIR TOKEN", or "none"
            const w = text.trim().split(" ")
            hk.dir = w.length === 2 ? w[0] : ""
            hk.token = w.length === 2 ? w[1] : ""
            hk.gathered = true
            if (hk.dir === "") shotLoader.active = false
            hk.step()
        }
    }
    Sh {
        id: squeeze
        property int gen: 0
        onResult: text => {
            if (gen !== hk.gen) return
            hk.squeezing = false
            hk.offer()
        }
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
