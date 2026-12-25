import QtQuick
import Quickshell
import qs

// Screen Mirroring (AirPlay with doubletake; the mirroring plugin, plugins/mirroring): the devices found, mirroring to one of
// them and the code a new one asks for. The plugin's `mirroring` command connects, doubletake-ctl says how it stands.
Scope {
    id: p
    property bool active: false             // it shows: read every 2 s
    property bool there: false              // the plugin is on and its daemon answers
    property var devices: []                // [{ name, model, ip }]
    property string state: "idle"           // idle | connecting | pin_required | streaming
    property string ip: ""                  // the device's, while not idle
    readonly property var device: devices.find(d => d.ip === ip) || null
    readonly property string name: device ? device.name : ""
    signal changing()                       // something that shows is about to change
    readonly property string script: Quickshell.env("HOME") + "/.local/bin/mirroring"

    function read() { if (!reader.running) reader.running = true }
    function mine(d) { return d.ip === ip && state !== "idle" }
    // "" for one not in use
    function says(d) { return !mine(d) ? "" : state === "streaming" ? "mirroring" : state === "pin_required" ? "waiting for the code" : "connecting…" }
    function glyph(d) { return /STR-|receiver|HomePod|AudioAccessory|speaker/i.test(d.name + " " + d.model) ? "speaker" : "tv" }
    // The desktop asks what to share next. here: the one who asks takes the code itself, so the launcher isn't opened for it
    function connect(d, here) { Quickshell.execDetached([script, "connect", d.ip].concat(here ? ["--code-in-settings"] : [])) }
    function stop() { changing(); state = "idle"; Quickshell.execDetached([script, "stop"]) }
    function pair(code) { Quickshell.execDetached([script, "pin", code]) }

    Timer { interval: 2000; repeat: true; running: p.active; triggeredOnStart: true; onTriggered: p.read() }
    // hostname's own errors stay out: Sh reads them with the answer, and a computer without it
    // found no screens (#5998). ip says the addresses there
    Sh {
        id: reader
        script: 'c="$HOME/.local/bin/doubletake-ctl"; [ -x "$c" ] || exit 0; "$c" status; echo; "$c" devices; echo; printf "{\\"self\\": \\"%s\\"}\\n" "$(hostname -I 2>/dev/null || ip -o addr show scope global 2>/dev/null | sed -E "s#.* inet6? ([^/ ]+).*#\\1#" | tr "\\n" " ")"'
        onResult: text => {
            const parts = text.trim().split(/\n(?=\{)/)   // three JSON objects: status, devices, and this computer's addresses
            let st = null, dev = null
            let self = []
            try { st = JSON.parse(parts[0]); dev = JSON.parse(parts[1]); self = JSON.parse(parts[2]).self.trim().split(/\s+/) } catch (e) {}
            const there = Plugins.has("mirroring") && st !== null && st.ok === true   // off: hidden, though doubletake runs
            // Only what can show a screen: not this computer's own receiver (AirPlay Receiver), nor a speaker. AirPlay's
            // listing doesn't say which can show video, so speakers are told by their model: Sonos (One, Era 300…),
            // HomePods, receivers
            const speaker = /^(One|One SL|Era \d+|Five|Play:\d|Move|Roam|Beam|Arc|Ray|Sub|Port|Amp|Connect)\b|HomePod|AudioAccessory|STR-/i
            const devices = dev && dev.devices ? dev.devices.filter(d => !self.includes(d.ip) && !speaker.test(d.model || ""))
                                                            .map(d => ({ name: d.name, model: d.model || "", ip: d.ip })) : []
            const state = st && st.state ? st.state : "idle"
            const ip = st && st.device_ip ? st.device_ip : ""
            if (there === p.there && state === p.state && ip === p.ip && JSON.stringify(devices) === JSON.stringify(p.devices)) return
            p.changing()
            p.there = there; p.state = state; p.ip = ip; p.devices = devices
        }
    }
}
