import QtQuick
import Quickshell
import Quickshell.Io

// Toast (a card in ToastStack): volume, screen or keyboard brightness, do not disturb and mic mute.
// The keybinding runs:  qs ipc call osd volume | brightness | kbd | dnd | mic
// (called only after wpctl / hypr/scripts/brightness / the dnd toggle, so this just reads the current state).
// note ICON TEXT MS shows a line of text for MS ms: hypr/scripts/close-guard's "Press ⌘W again to close" (#2555).
// A volume key also ticks (hypr/scripts/sounds event volume: off in Settings › Notifications › System sounds), at the
// new level, so you hear how loud it is; not when it's muted.
Toast {
    id: osd
    property real volume: 0
    property bool muted: false
    property real brightness: 0
    property string mode: "volume"      // "volume" | "brightness" | "kbd" | "dnd" | "mic" | "note"
    property bool dnd: false
    property bool micMuted: false
    property string micLabel: ""
    property string noteIcon: ""
    property string noteText: ""
    readonly property bool volumeMuted: mode === "volume" && muted
    // Muted, the level means nothing: the card is text like the mic's ("Mic off"), no grey bar (#3048)
    readonly property bool textMode: mode === "dnd" || mode === "mic" || mode === "note" || volumeMuted
    readonly property real level: mode === "volume" ? volume : brightness
    // Longer texts ("Unable to listen", a note) need a wider card; the centred text clears the icon on both sides
    cardWidth: mode === "note" || mode === "mic" && micLabel !== "" ? Math.max(mode === "note" ? 340 : 350, msg.implicitWidth + 96) : 280

    // reread(), not running = true: a key held down asks again while a read runs, which running = true dropped, leaving
    // the card a step behind; the read under way is dropped and runs again with the latest dev, so a screen's value is
    // never shown as the keyboard's (#4762)
    IpcHandler {
        target: "osd"
        function volume(): void { osd.mode = "volume"; readProc.reread() }
        function brightness(): void { osd.mode = "brightness"; brightProc.dev = "screen"; brightProc.reread() }
        function dnd(on: bool): void { osd.mode = "dnd"; osd.dnd = on; osd.show() }
        function mic(): void { osd.mode = "mic"; osd.micLabel = ""; micProc.reread() }
        function micblocked(): void { osd.mode = "mic"; osd.micMuted = true; osd.micLabel = "Unable to listen - mic muted"; osd.show() }   // F5 with the mic muted
        // F5 with the lid closed and no other microphone (hypr/scripts/dictate, #4168): a little longer, it's news
        function micnone(text: string): void { osd.mode = "mic"; osd.micMuted = true; osd.micLabel = text; osd.show(2500) }
        function note(icon: string, text: string, ms: int): void { osd.mode = "note"; osd.noteIcon = icon; osd.noteText = text; osd.show(ms) }
        function kbd(): void { osd.mode = "kbd"; brightProc.dev = "kbd"; brightProc.reread() }
    }

    Sh {
        id: readProc
        command: ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]
        onResult: text => {
            const m = text.match(/([\d.]+)/)
            osd.volume = m ? parseFloat(m[1]) : 0
            osd.muted = text.indexOf("[MUTED]") >= 0
            if (!osd.muted && osd.volume > 0)
                Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "event", "volume"])
            osd.show()
        }
    }
    Sh {
        id: micProc
        command: ["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"]
        onResult: text => {
            osd.micMuted = text.indexOf("[MUTED]") >= 0
            osd.show()
        }
    }
    Sh {
        id: brightProc
        // The percent on the eye's curve, as the sliders show it (hypr/scripts/brightness converts)
        property string dev: "screen"
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/brightness", dev]
        onResult: text => {
            const m = text.match(/"brightness": (\d+)/)
            osd.brightness = m ? parseInt(m[1]) / 100 : 0
            osd.show()
        }
    }
    // ms: how long it stays (a note's own time), otherwise 1.5 s
    function show(ms) { hide.interval = ms > 0 ? ms : 1500; shown = true; hide.restart() }
    Timer { id: hide; interval: 1500; onTriggered: osd.shown = false }

    Text {
        id: ico
        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
        text: Icons.g(osd.mode === "note" ? osd.noteIcon : osd.mode === "mic" ? (osd.micMuted ? "mic-off" : "mic") : osd.mode === "dnd" ? (osd.dnd ? "bell-off" : "bell") : osd.mode === "brightness" ? "sun" : osd.mode === "kbd" ? "keyboard" : osd.muted || osd.volume <= 0 ? "volume-x" : osd.volume < 0.34 ? "volume" : osd.volume < 0.67 ? "volume-1" : "volume-2")
        font { family: Icons.family; pixelSize: 18 }
        color: osd.volumeMuted ? Theme.dim : Theme.accent
    }
    Rectangle {
        id: track
        visible: !osd.textMode
        anchors { left: ico.right; leftMargin: 14; right: pct.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
        height: 6; radius: 3
        color: Theme.hover
        Rectangle {
            width: parent.width * Math.min(1, osd.level)
            height: parent.height; radius: 3
            color: Theme.primary
        }
    }
    Text {
        id: msg
        anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter }
        visible: osd.textMode
        text: (osd.volumeMuted ? "Muted" : osd.mode === "note" ? osd.noteText : osd.mode === "mic" ? (osd.micLabel !== "" ? osd.micLabel : (osd.micMuted ? "Mic off" : "Mic on"))
                                  : (osd.dnd ? "Do not disturb on" : "Notifications on")).toUpperCase()
        color: Theme.primary
        font { family: Theme.font; pixelSize: Theme.size.small; letterSpacing: 0.6 }
    }
    Text {
        id: pct
        visible: !osd.textMode
        anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
        width: 38; horizontalAlignment: Text.AlignRight
        text: Math.round(osd.level * 100) + "%"
        color: Theme.text
        font { family: Theme.font; pixelSize: Theme.size.small }
    }
}
