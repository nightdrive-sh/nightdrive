.pragma library
.import "Words.js" as Words

// How Photos Cloud stands, in words: for the sidebar's row and the panel it opens. s is `photos cloud status --json`, now what is
// under way (lib/cloud/progress.py's file) or null

function size(bytes) {
    for (const [unit, by] of [["TB", 1e12], ["GB", 1e9]])
        if (bytes >= by) { const n = bytes / by; return (n < 10 && n % 1 >= 0.05 ? n.toFixed(1) : String(Math.round(n))) + " " + unit }
    return bytes >= 1e6 ? Math.round(bytes / 1e6) + " MB" : Words.size(bytes)
}
function files(n) { return Words.number(n) + (n === 1 ? " file" : " files") }

// { glyph, tone: "" | "warn" | "bad", title, note (short: the sidebar's), more (whole sentences: the panel's), part: 0–1, -1 when how
// far it is can't be told, undefined when nothing is under way }. The worst of what is true comes first, but for what is under way
function state(s, now) {
    if (!s || !s.remote) return null
    if (now) return working(now)
    if (s.error) return { glyph: "cloud-alert", tone: "bad", title: s.error.kind === "state" ? "The cloud’s record is lost" : "The cloud needs you",
                          note: "Click to see", more: s.error.text + (s.ended && s.ended.what === "rebuild" ? " Reading it again stopped: " + s.ended.text : "") }
    if (s.held) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.held) + " gone from here", note: "Were they deleted?",
                         more: "They went from this computer at once, which may be a disk or a folder that is away. The cloud still has them, and nothing is done about them until you say." }
    const e = s.last_error || s.ended, left = s.waiting ? s.waiting.count : 0
    if (e) {
        const name = { full: "The cloud is full", unreachable: "Can’t reach the cloud", mismatch: "Damaged in the cloud", unread: "Not all could be read" }[e.kind] || "Sending has stopped"
        return { glyph: "cloud-alert", tone: e.kind === "unreachable" || e.kind === "unread" ? "warn" : "bad", title: name, note: left ? Words.number(left) + " to go" : "Click to see", more: e.text }
    }
    if (s.problems.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.problems.length) + " can’t go", note: "The others are there",
                                    more: "The others are in the cloud. These are tried again by themselves:" }
    if (s.not_come.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.not_come.length) + " can’t come", note: "To be kept here",
                                    more: "These are to be kept on this computer, and are tried again by themselves:" }
    if (s.wrong.length) return { glyph: "cloud-alert", tone: "bad", title: "Damaged in the cloud", note: files(s.wrong.length),
                                 more: "The cloud’s copy isn’t what was sent. What is on this computer too is sent again:" }
    if (left) {
        const why = !s.auto ? "Sending is off" : { offline: "Waits to be online", metered: "Waits for Wi-Fi" }[s.hold] || "Goes in a moment"
        return { glyph: s.auto && !s.hold ? "cloud-upload" : "cloud-off", tone: "", title: Words.number(left) + " to go", note: why,
                 more: !s.auto ? "New photos aren’t sent by themselves: that is off in Settings."
                     : { offline: "They are sent once this computer is online.", metered: "This network is metered, as a phone’s is, so they wait for another one. Upload Now sends them all the same." }[s.hold]
                       || "New photos are looked for every 15 minutes." }
    }
    return { glyph: "cloud-check", tone: "", title: "Up to date", note: files(s.cloud.count), more: "Everything on this computer is in the cloud too, and was read back from there." }
}
function working(now) {
    const n = now.of ? Words.number(Math.max(0, now.of - now.done)) : "", part = now.all ? now.bytes / now.all : now.of ? now.done / now.of : -1
    const left = now.all ? size(Math.max(0, now.all - now.bytes)) + " left" : ""
    switch (now.what) {
    case "upload": return { glyph: "cloud-upload", tone: "", title: n ? "Uploading " + n : "Finding photos", note: left, part: part,
                            more: n ? "Each file is read back from the cloud before it counts as sent." : "" }
    case "verify": return { glyph: "cloud-cog", tone: "", title: "Checking the cloud", note: n ? n + " to go" : "", part: part, more: "Every file there is read back and compared with what was sent." }
    case "free":   return { glyph: "cloud-cog", tone: "", title: "Making room", note: now.done ? Words.number(now.done) + " removed" : "", part: -1,
                            more: "The oldest originals leave this computer, each after its copy has been read back from the cloud." }
    default:       return { glyph: "cloud-cog", tone: "", title: "Reading the cloud", note: n ? n + " to go" : "", part: part, more: "The record of what is there is made again. Nothing there changes." }
    }
}

// What removing originals can't reach: "" when there is nothing to say of it
function stays(s) {
    const v = s.not_photos
    if (!v || !v.count) return ""
    return "Videos and raw files (" + size(v.bytes) + ") always stay here" + (v.bytes >= s.limit ? ", and are more than the limit alone." : ", and count towards the limit.")
}
// Why originals can't be removed yet; "" when they can
function notYet(s) {
    if (s.free || s.uploaded && s.verified) return ""
    return s.uploaded ? "Before it can be on, the whole cloud has to be read back once." : "Before it can be on, everything has to be in the cloud and be read back once."
}
