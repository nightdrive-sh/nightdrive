import QtQuick
import Quickshell
import qs.prefs
import "../../config/quickshell/prefs/VncSizes.js" as Sizes

// VNC Display's Add a display (plugin-parts lists it while the plugin is on; Settings › Other displays' Add a display row is
// VncDisplayLevels.qml's): the sizes `vnc-display add` knows, and Other device, a small form for any other: its width
// and height in pixels, a scale shown as the size things look (as Display's Scale), and a name. Once added, the device's
// page (VncDisplayLevels.qml's vncdevice) opens. The same form changes an added device's size and scale: its page's Size
// opens it with `editing` set (edit()), without the name, which is a field on that page.
// Launcher.qml asks it like its own level files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: a
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    VncPrefs { id: vnc; onChanging: a.launcher.keepSelection() }
    readonly property alias devices: vnc.devices     // for names that are free
    property bool home: false                 // also on the home Wi-Fi (--home)
    readonly property alias network: vnc.network     // the network the computer is on now, for that row
    // Other device's form
    property int formW: 0
    property int formH: 0
    property real formScale: 0                // 0 = the suggested one (suggest)
    property string formName: ""              // "" = tablet, phone or laptop, from its shape
    property string editing: ""               // the device whose size the form changes, "" = adding one

    readonly property var levels: ["vncadd", "vncother", "vncscale"]
    readonly property var inputs: ["vncother"]   // its fields: ⌘⇧V pastes into them (ClipPicker)
    readonly property string formTitle: editing !== "" ? "Settings › Other displays › " + label(editing) + " › Size"
                                                       : "Settings › Other displays › Add a display › Other device"
    readonly property var titles: ({ vncadd: "Settings › Other displays › Add a display", vncother: formTitle, vncscale: formTitle + " › Scale" })
    readonly property var parents: ({ vncadd: "otherdisplays", vncother: editing !== "" ? "vncdevice" : "vncadd", vncscale: "vncother" })

    function label(n) { return Sizes.label(n) }
    function display() { return launcher.pluginExts.find(e => e.levels.indexOf("vncdevice") >= 0) || null }
    function freeName(base) { return Sizes.freeName(base, devices) }
    readonly property bool sized: formW > 0 && formH > 0
    readonly property real useScale: formScale || (sized ? Sizes.suggest(formW, formH) : 2)
    readonly property string useName: formName || (formW > 0 && formW < formH ? "phone" : "tablet")
    function looks(s) { return Sizes.looks(formW, formH, s) }

    function footer(level) {
        if (level === "vncadd") return "Enter: add, and turn its display on"
        // The same on a field's row: its box and caret say what to do, and an empty footer would hide the line, the card
        // jumping as Tab goes from row to row
        if (level === "vncother") return editing !== "" ? "Enter: change, or set the size" : "Enter: change, or add the display"
        return ""
    }
    function opened() { vnc.read() }
    function entered(level) {
        vnc.error = null
        if (level === "vncadd") { vnc.readNetwork(); vnc.read() }
    }
    function shiftActivate(it) {}
    // Leaving Add for Display, or the size form for the device's page: the next form starts afresh
    Connections {
        target: a.launcher
        function onLevelChanged() {
            const l = a.launcher.level
            if (l === "otherdisplays" || l === "vncdevice") { a.home = false; a.formW = 0; a.formH = 0; a.formScale = 0; a.formName = ""; a.editing = "" }
        }
    }
    // The device page's Size (VncDisplayLevels.qml): the form with what the device has now
    function edit(d) {
        const p = Sizes.pixels(d)
        editing = d.name; vnc.error = null
        formW = p ? p.w : 0; formH = p ? p.h : 0; formScale = d.scale || 0
        launcher.go("vncother")
    }

    function items(level, q) {
        const l = launcher
        const tail = rows => {
            const why = vnc.says(editing)
            if (vnc.busy !== "") rows.push({ kind: "hint", name: vnc.busy })
            if (why !== "") rows.push({ kind: "note", name: why })
            return rows
        }
        if (level === "vncadd") {
            return tail([{ kind: "vnchome", name: "Also on the home Wi-Fi", glyph: "wifi", switchOn: home,
                           summary: network !== "" ? network : "not on a network now" },
                         { kind: "header", name: "Device" }]
                .concat(Sizes.KINDS.map(k => Object.assign({ kind: "vncnew" }, k)),
                        [{ kind: "nav", name: "Other device", glyph: "monitor-smartphone", target: "vncother", summary: "any size" }]))
        }
        if (level === "vncother") {
            // Width, height and name are fields: typed into their rows (FieldBox.qml), set with Enter
            return tail([{ kind: "vncfield", key: "width", field: true, name: "Width", glyph: "move-horizontal", unit: " px",
                           summary: formW ? formW + " px" : "", placeholder: "pixels" },
                         { kind: "vncfield", key: "height", field: true, name: "Height", glyph: "move-vertical", unit: " px",
                           summary: formH ? formH + " px" : "", placeholder: "pixels" },
                         { kind: "nav", name: "Scale", glyph: "zoom-in", target: "vncscale",
                           summary: sized ? "looks like " + looks(useScale) + " · " + useScale : "–" },
                         editing !== "" ? null : { kind: "vncfield", key: "name", field: true, name: "Name", glyph: "tag", summary: useName },
                         { kind: "vncform", name: editing !== "" ? "Set the size" : "Add the display", glyph: editing !== "" ? "check" : "plus",
                           dimmed: !sized, summary: sized ? undefined : "its width and height first" },
                         { kind: "header", name: "Common sizes" }].filter(r => r !== null)
                .concat(Sizes.COMMON.map(c => ({ kind: "vncfill", c: c, name: c.label, glyph: c.glyph,
                                           summary: (c.summary ? c.summary + " · " : "") + c.w + " × " + c.h }))))
        }
        if (level === "vncscale") {
            if (!sized) return l.hint("Its width and height first")
            const best = Sizes.suggest(formW, formH)
            return Sizes.SCALES.map(s => ({ kind: "vncpick", value: s, name: looks(s), glyph: s === useScale ? "check" : "monitor",
                                      summary: "scale " + s + (s === best ? " · suggested" : "") }))
        }
        return []
    }

    function activate(it) {
        const l = launcher
        if (it.kind === "vnchome") {
            if (network === "") { l.shakeNow(); return true }
            l.keepSelection(); home = !home; return true
        }
        if (it.kind === "vncnew") { add(it.device, freeName(it.device.split("-")[0])); return true }
        if (it.kind === "vncfield") {   // Enter: set, then on to the next row
            if (l.query.trim() !== "" && !commitField(it, l.query)) return true
            l.clearQuery(); l.keepSelection(); l.step(1)
            return true
        }
        if (it.kind === "vncpick") { formScale = it.value; l.back(); return true }
        if (it.kind === "vncfill") {
            l.keepSelection()
            formW = it.c.w; formH = it.c.h; formScale = 0; formName = freeName(it.c.name)
            return true
        }
        if (it.kind === "vncform") {
            if (!sized) { l.shakeNow(); return true }
            if (editing !== "") { resize(); return true }
            add(formW + "x" + formH + "@" + useScale, formName ? formName : freeName(useName))
            return true
        }
        return false
    }

    // A field's value, on Enter or on leaving its row (Launcher.qml's leaveField): a pixel count, or a name as `add`
    // takes it. False (and a shake) if it isn't one
    function commitField(it, text) {
        const t = text.trim().toLowerCase(), n = parseInt(t, 10)
        if (it.key === "name" ? !Sizes.goodName(t) : !/^\d+$/.test(t) || !Sizes.goodSide(n)) { launcher.shakeNow(); return false }
        launcher.keepSelection()
        if (it.key === "width") formW = n; else if (it.key === "height") formH = n; else formName = t
        return true
    }

    // Adds and turns its screen on, then opens its page
    function add(size, name) {
        vnc.add(size, name, home, () => { if (display() && (launcher.level === "vncadd" || launcher.level === "vncother")) display().show(name) })
    }
    // The device's new size, then back to its page; a connected device reconnects to it
    function resize() {
        vnc.resize(editing, formW, formH, useScale, () => { if (display()) display().refresh(); if (launcher.level === "vncother") launcher.back() })
    }
}
