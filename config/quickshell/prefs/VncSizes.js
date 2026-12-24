.pragma library

// VNC Display's devices in words and sizes (plugins/vnc-display), for the launcher's pages and Settings' (VncPrefs.qml)

// The sizes `vnc-display add` knows, in the order a user looks for them; the summary is the models a size fits
var KINDS = [
    { device: "ipad", name: "iPad", glyph: "tablet", summary: "11-inch, Air 11" },
    { device: "ipad-13", name: "iPad 13-inch", glyph: "tablet", summary: "Air 13, Pro 13" },
    { device: "ipad-mini", name: "iPad mini", glyph: "tablet" },
    { device: "iphone", name: "iPhone", glyph: "smartphone", summary: "15, 16" },
    { device: "iphone-max", name: "iPhone Pro Max", glyph: "smartphone" },
    { device: "macbook-16", name: "MacBook Pro 16-inch", glyph: "laptop", summary: "2021 and later" },
    { device: "display-4k", name: "4K display", glyph: "monitor", summary: "3840 × 2160 · looks like 1920 × 1080" }]
// Common screens of other makers
var COMMON = [
    { w: 2560, h: 1600, name: "tablet", label: "Android tablet", glyph: "tablet", summary: "Tab S9, Pixel" },
    { w: 1920, h: 1200, name: "tablet", label: "Smaller Android tablet", glyph: "tablet", summary: "Galaxy Tab A9+" },
    { w: 1080, h: 2400, name: "phone", label: "Android phone", glyph: "smartphone" },
    { w: 1920, h: 1080, name: "laptop", label: "Laptop", glyph: "laptop", summary: "Full HD" }]
var SCALES = [1, 1.25, 1.5, 2, 2.5, 3]
// 2–9, as virtual-display.lua and the top bar's device icons (1 is the main screen's)
var WORKSPACES = [9, 8, 7, 6, 5, 4, 3, 2]

// iPad, MacBook: the names `add` gives, as their makers write them
function label(n) {
    if (/^(ip(ad|hone)|macbook)/.test(n)) return n.replace(/^ipad/, "iPad").replace(/^iphone/, "iPhone").replace(/^macbook/, "MacBook")
    return n.charAt(0).toUpperCase() + n.slice(1)
}
// A device's size in pixels { w, h }, null when list doesn't say
function pixels(d) { const m = String(d.size || "").match(/^(\d+)x(\d+)/); return m ? { w: +m[1], h: +m[2] } : null }
// Taller than wide: a phone's icon
function phone(d) { const p = pixels(d); return p !== null && p.w < p.h }
function glyph(d) { return phone(d) ? "smartphone" : /^macbook/.test(d.name) ? "laptop" : /^display/.test(d.name) ? "monitor" : "tablet" }
// On, the display is there only while the device is connected (lib/serve.py): until then it waits for it
function says(d) { return !d.on ? "off" : d.connected ? "connected · workspace " + d.workspace : "on · waiting for the device" }
function looks(w, h, s) { return Math.round(w / s) + " × " + Math.round(h / s) }
// "2360 × 1640 · looks like 1180 × 820": the pixels, and the size things look at its scale
function sizeName(d) { const p = pixels(d); return p ? p.w + " × " + p.h + " · looks like " + looks(p.w, p.h, d.scale || 1) : "" }

// The scale that makes things about the size they are on such a device: a tablet's or laptop's short side ~800 px
// as things look (an iPad 11: 820), a phone's ~400 (an iPhone: 393)
function suggest(w, h) {
    const target = w >= h ? 800 : 400
    return SCALES.reduce((best, s) => Math.abs(Math.min(w, h) / s - target) < Math.abs(Math.min(w, h) / best - target) ? s : best, 1)
}
// ipad, then ipad2, ipad3…: `add` refuses a name that's taken
function freeName(base, devices) {
    if (!devices.some(d => d.name === base)) return base
    for (let n = 2; ; n++) if (!devices.some(d => d.name === base + n)) return base + n
}
// A name and a pixel count as `add`, `rename` and `size` take them
function goodName(t) { return /^[a-z0-9][a-z0-9-]{0,15}$/.test(t) }
function goodSide(n) { return n >= 320 && n <= 8192 }
// "2360 × 1640" as typed, { w, h } or null
function typed(text) {
    const m = String(text).trim().match(/^(\d+)\s*[x×*, ]\s*(\d+)$/i)
    return m && goodSide(+m[1]) && goodSide(+m[2]) ? { w: +m[1], h: +m[2] } : null
}
