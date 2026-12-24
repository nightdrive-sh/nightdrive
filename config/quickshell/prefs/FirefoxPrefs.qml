import Quickshell
import qs

// Firefox's links, tab bar and start (hypr/scripts/firefox-prefs). It reads them when it starts (user.js, userChrome.css)
Scope {
    id: p
    property var values: null               // { links: window|tab, tabbar: auto|always, startup: empty|restore }; null: not read, or no Firefox profile
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/firefox-prefs"
    // The switches: what each value is on, and off
    readonly property var switches: [
        { key: "links", on: "window", off: "tab", name: "Links from other apps in a new window", glyph: "app-window",
          sub: "A link from Mail or chat opens on its own, not among your tabs" },
        { key: "tabbar", on: "auto", off: "always", name: "Tab bar only with several tabs", glyph: "panel-top",
          sub: "One tab, no tab bar: more room for the page" },
        { key: "startup", on: "empty", off: "restore", name: "Start with an empty window", glyph: "history",
          sub: "A fresh start, not the last session’s tabs again" }]
    function isOn(s) { return values !== null && values[s.key] === s.on }
    function set(s, on) {
        const n = Object.assign({}, values); n[s.key] = on ? s.on : s.off; values = n
        writer.write([script, s.key, n[s.key]])
    }

    function read() { reader.reread() }
    Sh {
        id: reader
        command: [p.script, "status"]
        onResult: text => {
            if (writer.busy) return
            const t = text.trim()
            if (t === "none" || t === "") { p.values = null; return }
            const n = {}
            t.split(" ").forEach(kv => { const i = kv.indexOf("="); n[kv.slice(0, i)] = kv.slice(i + 1) })
            // Only a real change: the same again would draw the launcher's rows anew, and take its pick to the first
            if (JSON.stringify(n) !== JSON.stringify(p.values)) p.values = n
        }
    }
    Writes {
        id: writer
        name: "firefox"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "firefox-prefs failed")
            if (!busy) p.read()
        }
    }
}
