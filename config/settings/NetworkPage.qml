import Quickshell
import qs
import qs.prefs

// Network: Wi-Fi, Locations and Tailscale (the launcher's WifiLevels, PlacesLevels and TailscaleLevels, and the top bar's menus).
// Each is a page of its own. What the page itself shows of them is read as it opens; the rest, again and again, only
// while its own page is open
SettingsPage {
    id: page
    function read() { wifi.refresh(); places.read(); tail.read() }
    onInsideChanged: if (active) { if (inside === "wifi") wifi.open() }
    WifiState {
        id: wifi
        active: page.active && page.inside === "wifi"
        // The bar's icon at once, not at its next read
        onTurned: Quickshell.execDetached(["qs", "ipc", "call", "bar", "refreshModule", "wifi"])
    }
    WifiStuck { id: stuck; watching: wifi.active && wifi.on && wifi.activeNet === null }
    PlacesPrefs { id: places; active: page.active && page.inside === "places"; onFailed: why => page.said(why, true) }
    TailscaleState { id: tail; active: page.active && page.inside === "tailscale" }
    BarItems { id: bar }                    // where the Tailscale plugin is

    // Its id is the network's own, so the pick goes with it as it connects and changes its place
    function netId(ssid) { return "net:" + ssid }
    function forgetting(ssid) {
        return { question: "Forget " + ssid + "?", detail: "Its password is forgotten too.", action: "Forget", run: () => wifi.forget(ssid) }
    }
    // What failed, on its network's row, or on the switch once that network is gone
    readonly property bool failedHere: wifi.nets.some(n => n.ssid === wifi.failed)
    function network(n) {
        const joining = wifi.connecting === n.ssid, asks = n.secure && !n.known
        const row = { id: netId(n.ssid), comes: true, name: n.ssid, glyph: wifi.sigIcon(n.signal), section: wifi.activeNet ? "Other networks" : "Networks",
                      off: wifi.connecting !== "", text: joining ? "Connecting…" : n.known ? "Saved" : "", mark: asks ? "lock" : "",
                      note: wifi.failed === n.ssid ? wifi.message : undefined, remove: n.known ? forgetting(n.ssid) : undefined }
        return Object.assign(row, asks
            ? { kind: "text", secret: true, title: "Password for " + n.ssid, action: "Join", save: password => wifi.connectTo(n.ssid, password) }
            : { kind: "action", run: () => { if (wifi.connecting === "") wifi.connectTo(n.ssid, "") } })
    }
    function connected(n) {
        const link = wifi.link, read = link.band !== undefined, off = wifi.connecting !== ""
        return { id: netId(n.ssid), comes: true, kind: "page", name: n.ssid, glyph: wifi.sigIcon(n.signal), section: "Connected", off: off, remove: forgetting(n.ssid),
            note: wifi.failed === n.ssid ? wifi.message : undefined, text: wifi.connecting === n.ssid ? "…" : "", rows: [
            { id: "speed", kind: "info", name: "Speed", glyph: "gauge", text: "↓ " + wifi.fmtRate(wifi.rxRate) + "   ↑ " + wifi.fmtRate(wifi.txRate) },
            { id: "public-ip", kind: "copy", name: "Public IP", glyph: "globe", copy: wifi.publicIp, text: wifi.publicIp || (wifi.ipFailed ? "Unavailable" : "…") },
            { id: "local-ip", kind: "copy", name: "Local IP", glyph: "router", copy: link.ip || "", text: wifi.localLine },
            { id: "connection", kind: "info", name: "Connection", glyph: "radio-tower", text: wifi.linkLine },
            { id: "security", kind: "info", name: "Security", glyph: "lock", text: read ? link.sec || "None" : "…" },
            { id: "signal", kind: "info", name: "Signal", glyph: "signal",
              text: [typeof link.dbm === "number" ? link.dbm + " dBm" : "", link.width].filter(x => x).join(" · ") || "…" },
            { id: "router", kind: "copy", name: "Router", glyph: "house-wifi", copy: link.gw || "", text: [link.gw, link.bssid].filter(x => x).join(" · ") || "…" },
            { id: "dns", kind: "copy", name: "DNS", glyph: "server", copy: link.dns || "", text: read ? (link.dns || "").replace(/,/g, ", ") || "—" : "…" },
            { id: "disconnect", kind: "action", name: "Disconnect", glyph: "unplug", off: off, run: () => wifi.disconnect(n.ssid) },
            { id: "forget", kind: "action", name: "Forget network", glyph: "trash-2", off: off, ask: forgetting(n.ssid), run: () => wifi.forget(n.ssid) }] }
    }
    readonly property var others: wifi.nets.filter(n => !n.active)
    readonly property var wifiRows: [{ id: "on", name: "Wi-Fi", glyph: wifi.on ? "wifi" : "wifi-off", on: wifi.on, set: () => wifi.toggle(), off: !wifi.seen,
            note: wifi.message !== "" && !failedHere ? wifi.message : undefined }]
        // The firmware stopped answering (#5472): the switch can't bring it back, a reset can
        .concat(wifi.on && stuck.stuck ? [{ id: "reset", kind: "action", name: "Reset Wi-Fi", glyph: "rotate-ccw", off: stuck.resetting,
            note: "The Wi-Fi chip stopped answering. Asks for your password", text: stuck.resetting ? "Resetting…" : "", run: () => stuck.reset() }] : [])
        .concat(wifi.on && wifi.activeNet ? [connected(wifi.activeNet)] : [])
        .concat(!wifi.on ? [] : others.length ? others.map(network) : stuck.stuck ? []       // a wedged chip finds none
            : [{ id: "none", kind: "info", name: "Searching for networks…", glyph: "wifi-zero", section: wifi.activeNet ? "Other networks" : "Networks" }])
        .concat([{ id: "settings", kind: "action", opens: true, name: "Network settings…", glyph: "settings", section: "More",
            run: () => Quickshell.execDetached(["nm-connection-editor"]) }])

    // This network: the places it is in, each a switch, and a new one. Its id is the network's: on another one the page closes
    function here(ssid) {
        const mine = places.places.filter(p => p.wifi.includes(ssid)).map(p => p.name)
        return { id: "here:" + ssid, kind: "page", name: ssid, title: ssid + " is…", glyph: "map-pin-plus", section: "This network", text: mine.join(", ") || "Not a location",
            rows: places.places.map(p => ({ id: "in:" + p.name, name: p.name, glyph: "map-pin", on: p.wifi.includes(ssid), off: places.busy,
                    set: on => on ? places.add(p.name, ssid) : places.forget(p.name, ssid) }))
                .concat([{ id: "new", kind: "text", name: "New location…", title: ssid + " is…", glyph: "plus", action: "Add", hint: "A name for where you are: work, home.",
                    check: name => places.find(name) ? "There is a location by that name already" : "", save: name => places.add(name, ssid) }]) }
    }
    // Whether it is the home or work of Maps (plugins/maps/lib/homework.py has the names)
    function which(name) {
        const n = name.trim().toLowerCase()
        return ["home", "koti"].includes(n) ? "home" : ["work", "työ", "työpaikka", "office"].includes(n) ? "work" : ""
    }
    // The phone noticed on this computer's network: offered only where the computer is (on a cable it can't tell: anywhere)
    function noticed(p) {
        const n = places.notice && places.notice.place === p.name ? places.notice : null
        if (!n && !(places.phones.length && (p.here || !places.ssid))) return []
        const all = n && !places.phones.includes(n.phone) ? places.phones.concat([n.phone]) : places.phones
        return [{ id: "notice", kind: "choice", name: "Notice when you come and go", glyph: "smartphone", section: "Your phone", off: places.busy, wraps: true,
            value: n ? n.phone : "", text: n ? n.phone : "Off", options: [{ id: "", name: "Off" }].concat(all.map(x => ({ id: x, name: x }))),
            note: !n ? "For a computer that stays here: it notices your phone on its network, with Tailscale on in both"
                : n.here === null ? "The phone hasn't answered yet: is Tailscale on there?" : n.here ? "Here now" : "Away now",
            pick: v => places.noticePhone(p.name, v) }]
    }
    function place(p) {
        const ssid = places.ssid, off = places.busy
        const removing = { question: "Remove " + p.name + "?", detail: "Its networks stay saved.", action: "Remove", run: () => places.remove(p.name) }
        const offMap = { question: "Remove " + p.name + " from the map?", detail: (p.wifi.length ? "Its Wi-Fi networks stay. " : "") + "Your phone will no longer tell when you come and go.", action: "Remove", run: () => places.offMap(p.name) }
        return { id: "place:" + p.name, kind: "page", name: p.name, glyph: p.here ? "map-pin-check" : "map-pin", section: "Locations", note: places.nets(p), text: p.here ? "Here" : "",
            off: off, remove: removing, rows: p.wifi.map(w => ({ id: netId(w), kind: "item", name: w, glyph: "wifi", text: w === ssid ? "Now" : "", section: "Networks", off: off,
                    remove: { question: "Take " + w + " off " + p.name + "?", action: "Remove", run: () => places.forget(p.name, w) } }))
                .concat(ssid && !p.wifi.includes(ssid) ? [{ id: "add-now", kind: "action", name: "Add " + ssid, glyph: "plus", text: "The Wi-Fi now", section: "Networks", off: off,
                    run: () => places.add(p.name, ssid) }] : [],
                [{ id: "add", kind: "text", name: "Add another network…", title: "Add a network to " + p.name, glyph: "plus", section: "Networks", action: "Add",
                    hint: "Its name exactly as the list of networks has it.", check: w => p.wifi.includes(w) ? p.name + " has it already" : "",
                    save: w => places.add(p.name, w) }],
                noticed(p),
                // The circle is set on the phone (Companion), or in Maps by the address, Home's and Work's
                p.centre ? [{ id: "phone", kind: "info", name: "Arrival area", glyph: "smartphone", section: "On the map",
                    text: "Within " + p.centre.radius + " m" + (p.centre.address ? " of " + p.centre.address : ""), note: p.phone ? undefined : "Works once Companion on your phone follows your locations" }] : [],
                Plugins.has("maps") && which(p.name) ? [{ id: "address", kind: "action", opens: true, name: p.centre ? "Change address…" : "Add address…", glyph: "map", section: "On the map",
                    text: "In Maps", off: off, run: () => Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/maps", "address", which(p.name)]) }] : [],
                p.centre ? [{ id: "off-map", kind: "action", name: "Remove " + p.name + " from the map", glyph: "map-pin-off", section: "On the map", off: off, ask: offMap, run: offMap.run }] : [],
                [{ id: "remove", kind: "action", name: "Remove " + p.name, glyph: "trash-2", section: "More", off: off, ask: removing, run: removing.run }]) }
    }
    readonly property var placeRows: (places.ssid ? [here(places.ssid)]
            : [{ id: "nowhere", kind: "info", name: places.loaded ? "Not on Wi-Fi now" : "…", glyph: "wifi-off", section: "This network",
                 note: places.loaded ? "A location is a Wi-Fi network you name" : undefined }])
        .concat(places.loaded && !places.places.length ? [{ id: "none", kind: "info", name: "No locations yet", glyph: "map-pin", section: "Locations",
            note: "Remind and Schedule can wait for arriving at one or leaving it" }] : places.places.map(place))

    function machine(p, section) {
        return { id: "machine:" + (p.dns || p.ip), comes: true, kind: "copy", name: p.host, copy: p.ip, text: p.ip, section: section,
                 glyph: /mac/i.test(p.os) ? "laptop" : /ios|android/i.test(p.os) ? "smartphone" : "server" }
    }
    readonly property bool mustLogIn: tail.needsLogin && !tail.running
    function logIn() { tail.logIn(bar.plugin.menus.tailscale || "") }
    readonly property var tailRows: [{ id: "on", name: "Tailscale", glyph: tail.running ? "shield-check" : "shield-off", on: tail.running, off: !tail.seen || tail.busy,
            note: tail.message || undefined, set: () => page.mustLogIn ? page.logIn() : tail.toggle() }]       // tailscale up would only wait for the login
        .concat(mustLogIn ? [{ id: "login", kind: "action", opens: true, name: "Log in", glyph: "log-in", text: "In the browser", off: tail.busy, run: () => page.logIn() }] : [])
        .concat(!tail.running ? [] : (tail.selfIp ? [{ id: "self", kind: "copy", name: tail.selfName, copy: tail.selfIp, text: tail.selfIp, glyph: "laptop-minimal-check",
                section: "This computer" }] : [])
            .concat(tail.peers.map(p => machine(p, p.online ? "Online" : "Offline")), ...tail.others.map(o => o.peers.map(p => machine(p, o.owner))),
                [{ id: "admin", kind: "action", opens: true, name: "Admin console", glyph: "external-link", section: "More",
                   run: () => Quickshell.execDetached(["xdg-open", "https://login.tailscale.com/admin/machines"]) }]))

    controls: ({
        "wifi": { kind: "page", glyph: wifi.on ? "wifi" : "wifi-off", text: !wifi.seen ? "" : !wifi.on ? "Off" : wifi.activeSsid || "Not connected", rows: wifiRows },
        "places": { kind: "page", text: places.places.filter(p => p.here).map(p => p.name).join(", "), rows: placeRows },
        "tailscale": { kind: "page", glyph: tail.running ? "shield-check" : "shield-off", text: !tail.seen ? "" : tail.running ? "On" : tail.needsLogin ? "Not logged in" : "Off", rows: tailRows }
    })
}
