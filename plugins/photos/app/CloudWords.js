.pragma library
.import "Words.js" as Words

// How Photos Cloud stands, in words: for the sidebar's row and the panel it opens. s is `photos cloud status --json`, now what is
// under way (lib/cloud/progress.py's file) or null

function size(bytes) {
    for (const [unit, by] of [["TB", 1e12], ["GB", 1e9]])
        if (bytes >= by) { const n = bytes / by; return (n < 10 && n % 1 >= 0.05 ? n.toFixed(1) : String(Math.round(n))) + " " + unit }
    return bytes >= 1e6 ? Math.round(bytes / 1e6) + " MB" : Words.size(bytes)
}
function photos(n) { return Words.number(n) + (n === 1 ? " photo" : " photos") }
function files(n) { return Words.number(n) + (n === 1 ? " file" : " files") }

// Why nothing is under way just now, on either kind of computer; ICloudWords.js says the same
const HOLDS = { offline: "Waiting to be online", metered: "Waiting for Wi-Fi" }
// How often the timer looks for new photos, in minutes: read from the timer itself (units.every)
function every(s) { return s && s.every || 15 }

// { glyph, tone: "" | "warn" | "bad", title, note (short: the sidebar's), more (whole sentences: the panel's), part: 0–1, -1 when how
// far it is can't be told, undefined when nothing is under way }. The worst of what is true comes first, but for what is under way
function state(s, now) {
    if (!s || !s.remote) return null
    if (now) return working(now)
    if (s.reads) return looking(s)
    if (s.error) return { glyph: "cloud-alert", tone: "bad", title: s.error.kind === "state" ? "The cloud’s record is lost" : "The cloud needs you",
                          note: "Click to see", more: s.error.text + (s.ended && s.ended.what === "rebuild" ? " Reading it again stopped: " + s.ended.text : "") }
    if (s.held) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.held) + " gone from here", note: "Were they deleted?",
                         more: "They went from this computer at once, which may be a disk or a folder that is away. The cloud still has them, and nothing is done about them until you say." }
    const e = s.last_error || s.ended, left = s.waiting ? s.waiting.count : 0
    if (e) {
        const name = { full: "The cloud is full", unreachable: "Can’t reach the cloud", mismatch: "Damaged in the cloud", unread: "Not all could be read" }[e.kind] || "Uploading has stopped"
        return { glyph: "cloud-alert", tone: e.kind === "unreachable" || e.kind === "unread" ? "warn" : "bad", title: name, note: left ? Words.number(left) + " to upload" : "Click to see", more: e.text }
    }
    if (s.problems.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.problems.length) + " can’t be uploaded", note: "The others are there",
                                    more: "The others are in the cloud. These are tried again by themselves:" }
    if (s.not_come.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.not_come.length) + " can’t come", note: "To be kept here",
                                    more: "These are to be kept on this computer, and are tried again by themselves:" }
    if (s.wrong.length) return { glyph: "cloud-alert", tone: "bad", title: "Damaged in the cloud", note: files(s.wrong.length),
                                 more: "The cloud’s copy isn’t what was uploaded. What is on this computer too is uploaded again:" }
    if (left) {
        const why = !s.auto ? "Uploading is off" : HOLDS[s.hold] || "Starts within " + every(s) + " min"
        return { glyph: s.auto && !s.hold ? "cloud-upload" : "cloud-off", tone: "", title: Words.number(left) + " to upload", note: why,
                 more: !s.auto ? "New photos aren’t uploaded by themselves: that is off in Settings."
                     : { offline: "They are uploaded once this computer is online.", metered: "This network is metered, as a phone’s is, so they wait for another one. Upload Now uploads them all the same." }[s.hold]
                       || "New photos are looked for every " + every(s) + " minutes." }
    }
    return { glyph: "cloud-check", tone: "", title: "Up to date", note: files(s.cloud.count), more: "Everything on this computer is in the cloud too, and was read back from there." }
}
// On a computer that only looks at the cloud, which another one writes
function writer(s) { return s.writer || "another computer" }
function looking(s) {
    const by = "Photos on " + writer(s) + " uploads its library there, and this computer only looks at it: nothing done here changes it."
    if (s.ended) return { glyph: "cloud-alert", tone: s.ended.kind === "unreachable" ? "warn" : "bad", title: s.ended.kind === "unreachable" ? "Can’t reach the cloud" : "Can’t read the cloud",
                          note: s.none ? "Click to see" : "As it was last seen", more: s.ended.text }
    if (s.none) return { glyph: "cloud", tone: "", title: s.read ? "Nothing to show yet" : "Not read yet", note: "From " + writer(s),
                         more: s.read ? by + " It hasn’t uploaded the list of its photos yet: it does so at the end of its next upload." : by }
    const wait = !s.auto ? "Not looked at by itself" : HOLDS[s.hold] || ""
    return { glyph: "cloud", tone: "", title: "From " + writer(s), note: wait || photos(s.cloud.count), more: by }
}
function working(now) {
    const n = now.of ? Words.number(Math.max(0, now.of - now.done)) : "", part = now.all ? now.bytes / now.all : now.of ? now.done / now.of : -1
    const left = now.all ? size(Math.max(0, now.all - now.bytes)) + " left" : ""
    switch (now.what) {
    case "upload": return { glyph: "cloud-upload", tone: "", title: n ? "Uploading " + n : "Finding photos", note: left, part: part,
                            more: n ? "Each file is read back from the cloud before it counts as uploaded." : "" }
    case "verify": return { glyph: "cloud-cog", tone: "", title: "Checking the cloud", note: n ? n + " to go" : "", part: part, more: "Every file there is read back and compared with what was uploaded." }
    case "free":   return { glyph: "cloud-cog", tone: "", title: "Making room", note: now.done ? Words.number(now.done) + " removed" : "", part: -1,
                            more: "The oldest originals leave this computer, each after its copy has been read back from the cloud." }
    case "share":  return { glyph: "cloud-upload", tone: "", title: "Uploading small pictures", note: n ? n + " to go" : "", part: part,
                            more: "By these and a list of the photos, another computer can show your library, and this one after its disk is lost." }
    case "refresh": return { glyph: "cloud-cog", tone: "", title: "Getting small pictures", note: n ? n + " to go" : "", part: part, more: "What is new in the cloud comes to this computer’s timeline." }
    default:       return { glyph: "cloud-cog", tone: "", title: "Reading the cloud", note: n ? n + " to go" : "", part: part, more: "The record of what is there is made again. Nothing there changes." }
    }
}

// What is wrong with single photos, as { file, why }
function troubles(s) {
    if (!s) return []
    if (s.reads) return s.covered.map(f => ({ file: f, why: "This computer has another photo of this name, so the cloud’s isn’t on the timeline." }))
    return s.problems.concat(s.not_come, s.wrong.map(f => ({ file: f, why: "Its copy in the cloud is damaged or missing. If you find the photo elsewhere, put it back in your photos; photos cloud forget gives up on it." })),
        s.unmounted.map(f => ({ file: f || "Your photos", why: "Its disk isn’t mounted. Until it is, the cloud deletes nothing that has gone from here, as it may be on that disk." })))
}
// The panel's facts, as [name, text]; day(seconds) says when
function facts(s, day) {
    if (!s) return []
    const both = n => !n.count ? "Nothing" : (s.reads ? photos : files)(n.count) + "  ·  " + size(n.bytes), where = ["Where", s.remote]
    if (s.reads) return [["Written by", writer(s)], ["This computer", "Only looks at it"], ["In the cloud", both(s.cloud)],
                         ["Opened, and still here", both(s.cached) + (s.cached.count ? " of " + size(s.limit) : "")],
                         ["Last looked at", day(s.read)], ["List uploaded there", day(s.made)]].concat(s.pictures ? [["Small pictures to come", Words.number(s.pictures)]] : [], [where])
    return [["Written by", s.last_error && s.last_error.kind === "writer" ? s.writer : s.writer + " (this computer)"], ["In the cloud", both(s.cloud)], ["Still to upload", both(s.waiting)], ["On this computer", both(s.local)],
            ["Only in the cloud", s.only_cloud ? files(s.only_cloud) + (s.unseen ? "  ·  " + Words.number(s.unseen) + " not on the timeline (photos cloud fetch --all brings them here)" : "") : "Nothing"], ["Last uploaded", day(s.uploaded)], ["Last read back whole", day(s.verified)]]
        .concat(s.free ? [["Towards the limit", size(s.here.bytes) + " of " + size(s.limit)]] : [], s.kept ? [["Always kept here", files(s.kept)]] : [], [where])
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
