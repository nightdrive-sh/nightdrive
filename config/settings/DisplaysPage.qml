import Quickshell
import qs
import qs.prefs
import "prefs/VncSizes.js" as Sizes

// Displays: the brightnesses and night light (the launcher's DisplayLevels). The screens' picture and their own settings are
// one view (displays/ArrangeView.qml), which each of its rows opens at its part. Other displays: Screen Mirroring's AirPlay
// devices and VNC Display's (MirroringLevels, and the plugin's own levels), each where its plugin is on
SettingsPage {
    id: page
    property string within: ""              // Other displays' row whose page is open
    readonly property bool others: active && inside === "other-displays"
    function read() { light.read(); mir.read(); if (hasVnc) vnc.read() }
    onOthersChanged: if (others && hasVnc) vnc.readNetwork()
    onWithinChanged: revealed = false
    Brightness { id: light; active: page.active }
    MirrorPrefs { id: mir; active: page.others }

    readonly property bool hasVnc: Plugins.has("vnc-display")
    property bool home: false               // the next one added listens on the home Wi-Fi too
    property bool revealed: false           // the open device's password, until its page is left
    function vncId(d) { return "vnc:" + d.port }        // its own as long as it is there, also under a new name
    VncPrefs {
        id: vnc
        active: page.others && page.hasVnc
        cur: page.others && page.within !== "" ? (devices.find(d => page.vncId(d) === page.within) || {}).name || "" : ""
    }

    function level(which) {
        return { kind: "slider", off: light[which] < 0, value: Math.max(0, light[which]), set: v => light.set(v, which), step: d => light.step(d, which) }
    }
    function cap(text) { return text.charAt(0).toUpperCase() + text.slice(1) }

    function airplay(d) {
        const mine = mir.mine(d)
        return { id: "mirror:" + d.ip, comes: true, kind: "action", name: d.name, glyph: mir.glyph(d), section: "Screen Mirroring", text: cap(mir.says(d)), mark: mine && mir.state === "streaming" ? "check" : "",
                 note: mine ? "Enter stops it" : undefined, run: () => mine ? mir.stop() : mir.connect(d, true) }
    }
    readonly property var mirrorRows: !mir.there ? [] : (mir.state === "pin_required" ? [{ id: "mirror-code", comes: true, kind: "text", name: "Type the code on " + (mir.name || "the TV") + "…",
                title: "Pair with " + (mir.name || "the TV"), glyph: "key-round", section: "Screen Mirroring", action: "Pair", hint: "The code it shows now. It asks only once.", save: code => mir.pair(code) }] : [])
        .concat(mir.devices.length ? mir.devices.map(airplay) : [{ id: "mirror-none", kind: "info", name: "Looking for AirPlay devices…", glyph: "tv", section: "Screen Mirroring" }])

    // ---- A device's own page ----
    function workspaces(d) {
        return Sizes.WORKSPACES.map(w => {
            const other = vnc.devices.find(x => x.name !== d.name && x.workspace === w)
            return { id: w, name: "Workspace " + w, glyph: "layout-grid", detail: other ? "Swaps with " + Sizes.label(other.name) : "⌘" + w }
        })
    }
    function scales(d, p) {
        const best = Sizes.suggest(p.w, p.h), all = Sizes.SCALES.includes(d.scale) || !d.scale ? Sizes.SCALES : Sizes.SCALES.concat([d.scale]).sort((a, b) => a - b)
        return all.map(s => ({ id: s, name: Sizes.looks(p.w, p.h, s), glyph: "monitor", detail: s + "×" + (s === best ? " · suggested" : "") }))
    }
    function copies(id, name, glyph, value, note) { return { id: id, kind: "copy", name: name, glyph: glyph, copy: value, text: value || "Tailscale is off", note: note || undefined, section: "Connect" } }
    function connecting(i) {
        const at = host => host ? host + ":" + i.port : ""
        return [{ id: "qr", kind: "action", opens: true, name: "Show QR code", glyph: "qr-code", section: "Connect", note: "For the camera, the password beside it",
                  run: () => Quickshell.execDetached(["qs", "ipc", "call", "vnc-display", "card", i.name]) },
                copies("address", "Address", "globe", at(i.tailscale))]
            .concat(i.tailscale_ip && i.tailscale_ip !== i.tailscale ? [copies("ip", "IP address", "globe", at(i.tailscale_ip))] : [],
                !i.home_name ? [] : i.home ? [copies("home", "At home", "house", at(i.home), "On " + i.home_name)]
                    : [{ id: "home", kind: "info", name: "At home", glyph: "house", section: "Connect", text: "Not on " + i.home_name + " now" }],
                [copies("user", "User", "user", i.username),
                 // Out of sight until asked for, so a screenshot doesn't give it away
                 revealed ? { id: "password", kind: "copy", secret: true, name: "Password", glyph: "eye", copy: i.password, text: i.password, section: "Connect" }
                          : { id: "password", kind: "action", name: "Password", glyph: "eye-off", text: "•".repeat(8), note: "Enter shows it, and then copies it", section: "Connect", run: () => page.revealed = true },
                 // DES, the only login macOS's Screen Sharing has for wayvnc: off unless this device needs it (#1926)
                 { id: "screen-sharing", kind: "switch", name: "macOS Screen Sharing", glyph: "laptop", on: i.screen_sharing === true, set: on => vnc.share(i.name, on), off: vnc.busy !== "", section: "Connect",
                   note: "Its old, weaker VNC password, over Tailscale" }])
    }
    function device(d) {
        const n = d.name, name = Sizes.label(n), off = vnc.busy !== "", p = Sizes.pixels(d), said = vnc.says(n)
        const going = { question: "Remove " + name + "?", detail: "Its display goes, and its password stops working.", action: "Remove", run: () => vnc.remove(n) }
        return { id: vncId(d), kind: "page", name: name, glyph: Sizes.glyph(d), section: "VNC Display", text: cap(Sizes.says(d)), note: said || undefined, off: off, remove: going, rows: [
            { id: "on", name: "Display", glyph: Sizes.glyph(d), on: d.on, set: on => vnc.turn(n, on), off: off, note: vnc.busy || said || cap(Sizes.says(d)), wraps: true },
            { id: "workspace", kind: "choice", name: "Workspace", glyph: "layout-grid", value: d.workspace, off: off, options: workspaces(d), pick: w => { if (w !== d.workspace) vnc.move(n, w) } },
            { id: "place", kind: "view", view: "displays", at: d.output, name: "Place", title: "Arrange displays", glyph: "move", text: d.place === "away" ? "Away" : "", note: "Beside your displays, or away" }]
            .concat(!p ? [] : [
                { id: "size", kind: "text", name: "Size", title: "Size of " + name, glyph: "scaling", value: p.w + " × " + p.h, off: off, action: "Set", hint: page.sizeHint + " A connected device reconnects.",
                  check: page.sizeCheck, save: t => { const s = Sizes.typed(t); vnc.resize(n, s.w, s.h, d.scale || Sizes.suggest(s.w, s.h)) } },
                { id: "scale", kind: "choice", name: "Scale", glyph: "zoom-in", value: d.scale, text: "Looks like " + Sizes.looks(p.w, p.h, d.scale || 1), off: off, options: scales(d, p),
                  pick: s => { if (s !== d.scale) vnc.resize(n, p.w, p.h, s) } }],
                [{ id: "name", kind: "text", name: "Name", glyph: "tag", value: n, off: off, action: "Rename", hint: "It is also the user the device logs in with.",
                   check: t => !Sizes.goodName(t.toLowerCase()) ? "Letters a–z, numbers and dashes, 16 at the most" : vnc.devices.some(x => x.name === t.toLowerCase() && x.name !== n) ? "Another device has that name" : "",
                   save: t => vnc.rename(n, t.toLowerCase()) }],
                vnc.cur === n && vnc.info ? connecting(vnc.info) : [{ id: "reading", kind: "info", name: "Reading how it connects…", glyph: "globe", section: "Connect" }],
                [{ id: "remove", kind: "action", name: "Remove " + name, glyph: "trash-2", section: "More", off: off, ask: going, run: going.run }]) }
    }

    // ---- A new one ----
    readonly property string sizeHint: "Width × height in the device’s own pixels: 2560 × 1600."
    function sizeCheck(text) { return Sizes.typed(text) ? "" : "Two numbers from 320 to 8192, as in 2560 × 1600" }
    function add(size, base) { vnc.add(size, Sizes.freeName(base, vnc.devices), home && vnc.network !== "") }
    function sized(w, h) { return w + "x" + h + "@" + Sizes.suggest(w, h) }
    readonly property var kinds: Sizes.KINDS.map(k => ({ id: k.device, name: k.name, glyph: k.glyph, detail: (k.summary || "").split(" · ")[0], base: k.device.split("-")[0] }))
        .concat(Sizes.COMMON.map((c, i) => ({ id: sized(c.w, c.h), name: c.label, glyph: c.glyph, detail: c.w + " × " + c.h, base: c.name, line: i === 0 })))
    readonly property var addRows: [
        { id: "add", kind: "choice", name: "Add a display…", glyph: "plus", section: "New display", off: vnc.busy !== "", text: vnc.busy === "Adding…" ? vnc.busy : "", options: kinds,
          note: vnc.says("") || (vnc.devices.length ? undefined : "An iPad, a phone or any device with a VNC app"), wraps: true, pick: id => add(id, kinds.find(k => k.id === id).base) },
        { id: "add-size", kind: "text", name: "Add another size…", glyph: "plus", section: "New display", off: vnc.busy !== "", action: "Add", hint: sizeHint, check: sizeCheck,
          save: t => { const s = Sizes.typed(t); add(sized(s.w, s.h), s.w < s.h ? "phone" : "tablet") } },
        { id: "add-home", kind: "switch", name: "Also on the home Wi-Fi", glyph: "wifi", section: "New display", on: home && vnc.network !== "", off: vnc.network === "", set: on => page.home = on,
          note: vnc.network !== "" ? "The next one you add connects over " + vnc.network + " too, not only Tailscale" : "Not on a network now", wraps: true }]
    readonly property var otherRows: mirrorRows.concat(hasVnc ? vnc.devices.map(device).concat(addRows) : [])
    readonly property string inUse: (mir.state === "streaming" && mir.name ? [mir.name] : []).concat(vnc.devices.filter(d => d.on).map(d => Sizes.label(d.name))).join(", ")

    controls: ({
        "brightness": level("screen"),
        "keyboard-backlight": level("keys"),
        "night-light": { kind: "switch", on: light.night === "on", set: on => light.setNight(on) },
        "arrange-displays": { kind: "view", view: "displays" },
        "resolution": { kind: "view", view: "displays", at: "resolution" },
        "scale": { kind: "view", view: "displays", at: "scale" },
        "refresh-rate": { kind: "view", view: "displays", at: "refresh-rate" },
        "other-displays": { kind: "page", text: inUse, rows: otherRows.length ? otherRows : [{ id: "none", kind: "info", name: "Screen Mirroring isn’t running", glyph: "tv" }] }
    })
}
