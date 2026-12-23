.pragma library
// nmcli's output, for the network menu, its wired profiles and the launcher's Wi-Fi.

// A line of `nmcli -t`: fields separated by ':', a ':' inside a field escaped as \:
function split(line) {
    const out = []
    let cur = ""
    for (let i = 0; i < line.length; i++) {
        const c = line[i]
        if (c === "\\" && i + 1 < line.length) cur += line[++i]
        else if (c === ":") { out.push(cur); cur = "" }
        else cur += c
    }
    out.push(cur)
    return out
}

// What a command that failed said last, without nmcli's "Error: "
function error(text) {
    const lines = text.trim().split("\n")
    return (lines[lines.length - 1] || "Failed").replace(/^Error:\s*/, "")
}

// `nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list` → [{ ssid, signal, secure, active, known }], one for each
// network (its strongest access point, or the one in use), the one in use first, then by signal. known: { ssid: true }
function networks(text, known) {
    const by = {}
    for (const line of text.split("\n")) {
        const f = split(line)
        if (f.length < 4 || f[1] === "") continue
        const n = { ssid: f[1], signal: parseInt(f[2]) || 0, secure: f[3] !== "" && f[3] !== "--", active: f[0] === "*", known: !!known[f[1]] }
        const old = by[n.ssid]
        if (!old || n.active || (!old.active && n.signal > old.signal)) by[n.ssid] = n
    }
    return Object.values(by).sort((a, b) => (b.active - a.active) || (b.signal - a.signal))
}
