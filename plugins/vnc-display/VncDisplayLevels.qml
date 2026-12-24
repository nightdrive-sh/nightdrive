import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.prefs
import "../../config/quickshell/prefs/VncSizes.js" as Sizes

// VNC Display's part of the launcher (plugin-parts lists it while the plugin is on): its rows in Settings › Other displays
// (displayRows: each device, on or off, and Add a display, whose pages are VncAddLevels.qml's), and a device's page (its
// screen on or off, its workspace, place (Settings' Arrange displays), size (VncAddLevels.qml's form) and name, how to connect, remove). What it knows and does is the
// desktop's prefs/VncPrefs.qml, which Settings' Displays page uses too; bin/vnc-display does the work.
// The password stays out of the rows until asked for (Enter on its row, or the QR card: VncDisplayCard.qml), so a
// screenshot of the launcher doesn't give it away.
// Launcher.qml asks it like its own level files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: v
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    // The password not kept around once the page is left
    VncPrefs { id: vnc; connects: v.launcher !== null && v.launcher.level === "vncdevice"; onChanging: v.launcher.keepSelection() }
    readonly property alias devices: vnc.devices
    readonly property alias cur: vnc.cur      // the device whose page is open
    readonly property alias info: vnc.info    // how it connects, null while loading
    property bool reveal: false               // its password shown on its row: until leaving the page

    readonly property var levels: ["vncdevice", "vncws"]
    readonly property var inputs: ["vncdevice"]   // its Name field: ⌘⇧V pastes into it (ClipPicker)
    readonly property var titles: ({ vncdevice: "Settings › Other displays › " + label(cur),
                                     vncws: "Settings › Other displays › " + label(cur) + " › Workspace" })
    readonly property var parents: ({ vncdevice: "otherdisplays", vncws: "vncdevice" })

    function label(n) { return Sizes.label(n) }
    function addr(host, port) { return host + ":" + port }

    // Settings › Other displays, with AirPlay's (DisplayLevels.qml asks every plugin's file for displayRows); `active`: on.
    function displayRows() {
        const r = []
        for (const d of devices)
            r.push({ kind: "vncopen", dev: d.name, name: label(d.name), glyph: Sizes.glyph(d), summary: Sizes.says(d),
                     active: d.on })
        r.push({ kind: "nav", name: "Add a display", glyph: "plus", target: "vncadd",
                 summary: devices.length === 0 ? "an iPad, iPhone or any device with a VNC app" : undefined })
        return r
    }

    function footer(level, query) {
        if (level === "vncdevice") return "Enter: the display on or off, show the password, copy the address or the shown password"
        return ""
    }
    function opened() { vnc.read() }
    function refresh() { vnc.read() }                // VncAddLevels.qml, once it has changed one
    function show(name) { vnc.cur = name; vnc.read(); launcher.go("vncdevice") }    // … added one
    function entered(level) {
        vnc.error = null
        if (level === "vncdevice") { reveal = false; vnc.readInfo() }
    }
    function shiftActivate(it) {}

    // The display level isn't this file's, so its entering isn't told here: the list is read again on the way in
    Connections {
        target: v.launcher
        function onLevelChanged() {
            if (v.launcher.level === "otherdisplays" || v.launcher.level === "settings") vnc.read()
            if (v.launcher.level !== "vncdevice") v.reveal = false
        }
    }
    function items(level, q) {
        const l = launcher
        if (level === "vncdevice") {
            if (info === null) return l.hint(vnc.says(cur) || "Loading…")
            const i = info
            const rows = [{ kind: "vncswitch", name: "Display", glyph: Sizes.phone(dev()) ? "smartphone" : "tablet", switchOn: i.on },   // the workspace is on its own row
                          { kind: "nav", name: "Workspace", glyph: "layout-grid", target: "vncws", summary: "⌘" + i.workspace },
                          // Where it is beside the desk's screens, or away: Settings' Arrange displays, with it picked
                          { kind: "vncarrange", name: "Place", glyph: "move", summary: dev().place === "away" ? "Away" : undefined,
                            footer: "Enter: open Settings  ·  drag it beside your displays, or to Away" },
                          { kind: "vncsize", name: "Size", glyph: "scaling", summary: Sizes.sizeName(dev()) },
                          // Typed into in place (FieldBox.qml), set with Enter or by leaving the row: rename
                          { kind: "vncname", key: "name", field: true, name: "Name", glyph: "tag", summary: cur },
                          { kind: "header", name: "Connect" },
                          { kind: "vncqr", name: "Show QR code", glyph: "qr-code" },
                          { kind: "stat", name: "Address", glyph: "globe", summary: addr(i.tailscale, i.port),
                            copy: addr(i.tailscale, i.port) }]
            if (i.tailscale !== i.tailscale_ip && i.tailscale_ip !== "")
                rows.push({ kind: "stat", name: "IP address", glyph: "globe", summary: addr(i.tailscale_ip, i.port),
                            copy: addr(i.tailscale_ip, i.port) })
            if (i.home_name)
                rows.push({ kind: "stat", name: "At home", glyph: "house", copy: i.home ? addr(i.home, i.port) : undefined,
                            summary: i.home ? addr(i.home, i.port) + " · on " + i.home_name : "on " + i.home_name + " · not on it now" })
            // DES, the only login macOS's Screen Sharing has for wayvnc: off unless this device needs it (#1926)
            rows.push({ kind: "vncshare", name: "macOS Screen Sharing", glyph: "laptop", switchOn: i.screen_sharing === true,
                        summary: "the old VNC password, over Tailscale" })
            rows.push({ kind: "stat", name: "User", glyph: "user", summary: i.username, copy: i.username },
                      // Enter shows it; shown, Enter and ⌘C copy it past the clipboard history (the launcher's `sensitive`)
                      reveal ? { kind: "stat", name: "Password", glyph: "eye", summary: i.password, copy: i.password, sensitive: true }
                             : { kind: "vncpass", name: "Password", glyph: "eye-off", summary: "•".repeat(i.password.length) },
                      { kind: "header", name: "" },
                      { kind: "vncremove", name: "Remove " + label(cur), glyph: "trash-2", armKey: "vncrm:" + cur,
                        armHint: "Enter again: remove, its password stops working", summary: "its display and its password" })
            return said(rows)
        }
        if (level === "vncws") {
            // One another device has is swapped with it
            const mine = (dev().workspace) || 0
            const rows = Sizes.WORKSPACES.map(w => {
                const other = devices.find(d => d.name !== cur && d.workspace === w)
                return { kind: "vncws", ws: w, name: "Workspace " + w, glyph: w === mine ? "check" : "layout-grid",
                         summary: w === mine ? "current · ⌘" + w : other ? label(other.name) + "'s: swaps with it" : "⌘" + w }
            })
            return said(rows)
        }
        return []
    }
    function said(rows) {
        if (vnc.busy !== "") rows.push({ kind: "hint", name: vnc.busy })
        if (vnc.says(cur) !== "") rows.push({ kind: "note", name: vnc.says(cur) })
        return rows
    }
    function dev() { return vnc.dev || {} }
    function adder() { return launcher.pluginExts.find(e => e.levels.indexOf("vncother") >= 0) || null }

    function activate(it) {
        const l = launcher
        if (it.kind === "vncopen") { vnc.cur = it.dev; l.go("vncdevice"); return true }
        if (it.kind === "vncswitch") {
            vnc.turn(cur, !info.on)
            return true
        }
        if (it.kind === "vncws") {
            if (it.ws === dev().workspace) { l.back(); return true }
            vnc.move(cur, it.ws, () => { if (l.level === "vncws") l.back() })
            return true
        }
        if (it.kind === "vncarrange") {
            l.open = false
            Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/nightdrive", "displays", "select", dev().output])
            return true
        }
        if (it.kind === "vncsize") { if (adder()) adder().edit(dev()); return true }
        if (it.kind === "vncname") {   // Enter: rename to what was typed
            // The row kept first: rename()'s busy row resets the list's selection at once, so later it would keep that
            l.keepSelection()
            const text = l.query
            l.clearQuery()
            if (text.trim() !== "") commitField(it, text)
            return true
        }
        if (it.kind === "vncshare") {
            vnc.share(cur, !info.screen_sharing)
            return true
        }
        if (it.kind === "vncpass") { l.keepSelection(); reveal = true; return true }
        if (it.kind === "vncqr") { card.show(info); l.open = false; return true }
        if (it.kind === "vncremove") {
            if (l.armed !== it.armKey) { l.keepSelection(); l.armed = it.armKey; disarm.restart(); return true }
            l.armed = ""
            vnc.remove(cur, () => { if (l.level === "vncdevice") l.back() })
            return true
        }
        return false
    }
    // The Name field's value, on Enter or on leaving its row (Launcher.qml's leaveField): a name as `rename` takes it.
    // The page follows the device to its new name
    function commitField(it, text) {
        const t = text.trim().toLowerCase()
        if (!Sizes.goodName(t)) { launcher.shakeNow(); return false }
        if (t === cur) return true
        if (devices.some(d => d.name === t)) { vnc.error = { of: cur, why: label(t) + " is already a device's name" }; return false }
        vnc.rename(cur, t, () => { vnc.cur = t })
        return true
    }
    Timer { id: disarm; interval: 4000; onTriggered: if (v.launcher.armed.startsWith("vncrm:")) v.launcher.armed = "" }

    // Settings' Show QR code: qs ipc call vnc-display card NAME
    IpcHandler {
        target: "vnc-display"
        function card(name: string): void { cardProc.command = [vnc.script, "show", name, "--json"]; cardProc.running = true }
    }
    Sh {
        id: cardProc
        onResult: text => { try { card.show(JSON.parse(text)) } catch (e) {} }      // no such device
    }
    VncDisplayCard { id: card }
}
