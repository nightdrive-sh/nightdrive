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
        const name = { full: "The cloud is full", unreachable: "Can’t reach the cloud", mismatch: "Damaged in the cloud", unread: "Not everything could be checked" }[e.kind] || "Uploading has stopped"
        return { glyph: "cloud-alert", tone: e.kind === "unreachable" || e.kind === "unread" ? "warn" : "bad", title: name, note: left ? Words.number(left) + " to upload" : "Click to see", more: e.text }
    }
    if (s.problems.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.problems.length) + " can’t be uploaded", note: "The others are there",
                                    more: "The others are in the cloud. These are tried again automatically:" }
    if (s.not_come.length) return { glyph: "cloud-alert", tone: "warn", title: Words.number(s.not_come.length) + " can’t be downloaded", note: "To be kept here",
                                    more: "You chose to keep these on this computer. They are tried again automatically:" }
    if (s.wrong.length) return { glyph: "cloud-alert", tone: "bad", title: "Damaged in the cloud", note: files(s.wrong.length),
                                 more: "The cloud’s copy isn’t what was uploaded. What is on this computer too is uploaded again:" }
    if (left) {
        const why = !s.auto ? "Uploading is off" : HOLDS[s.hold] || "Starts within " + every(s) + " min"
        return { glyph: s.auto && !s.hold ? "cloud-upload" : "cloud-off", tone: "", title: Words.number(left) + " to upload", note: why,
                 more: !s.auto ? "New photos are not uploaded automatically. You can turn that on in Settings."
                     : { offline: "They are uploaded once this computer is online.", metered: "You are on mobile data, so they wait for Wi-Fi. Upload Now uploads them anyway." }[s.hold]
                       || "Photos looks for new photos every " + every(s) + " minutes." }
    }
    return { glyph: "cloud-check", tone: "", title: "Up to date", note: files(s.cloud.count), more: "All your photos are in the cloud." }
}
// On a computer that only looks at the cloud, which another one writes
function writer(s) { return s.writer || "another computer" }
function looking(s) {
    const by = "Photos on " + writer(s) + " uploads its library there, and this computer only looks at it: nothing done here changes it."
    if (s.ended) return { glyph: "cloud-alert", tone: s.ended.kind === "unreachable" ? "warn" : "bad", title: s.ended.kind === "unreachable" ? "Can’t reach the cloud" : "Can’t read the cloud",
                          note: s.none ? "Click to see" : "As it was last seen", more: s.ended.text }
    if (s.none) return { glyph: "cloud", tone: "", title: s.read ? "Nothing to show yet" : "Not read yet", note: "From " + writer(s),
                         more: s.read ? by + " It hasn’t uploaded the list of its photos yet: it does so at the end of its next upload." : by }
    const wait = !s.auto ? "Not updated automatically" : HOLDS[s.hold] || ""
    return { glyph: "cloud", tone: "", title: "From " + writer(s), note: wait || photos(s.cloud.count), more: by }
}
function working(now) {
    const n = now.of ? Words.number(Math.max(0, now.of - now.done)) : "", part = now.all ? now.bytes / now.all : now.of ? now.done / now.of : -1
    const left = now.all ? size(Math.max(0, now.all - now.bytes)) + " left" : ""
    switch (now.what) {
    case "upload": return { glyph: "cloud-upload", tone: "", title: n ? "Uploading " + n : "Finding photos", note: left, part: part,
                            more: n ? "Each file is checked in the cloud after it is uploaded." : "" }
    case "verify": return { glyph: "cloud-cog", tone: "", title: "Checking the cloud", note: n ? n + " files left" : "", part: part, more: "Every file in the cloud is compared with what was uploaded. You can keep using Photos." }
    case "free":   return { glyph: "cloud-cog", tone: "", title: "Freeing up space", note: now.done ? Words.number(now.done) + " removed" : "", part: -1,
                            more: "The oldest photos are removed from this computer, each after its copy in the cloud has been checked. They still show in Photos." }
    case "share":  return { glyph: "cloud-upload", tone: "", title: "Uploading small pictures", note: n ? n + " left" : "", part: part,
                            more: "With these another computer can show your library, and so can this one if its disk is lost." }
    case "refresh": return { glyph: "cloud-cog", tone: "", title: "Downloading small pictures", note: n ? n + " left" : "", part: part, more: "New photos in the cloud then show on this computer." }
    default:       return { glyph: "cloud-cog", tone: "", title: "Reading the cloud", note: n ? n + " left" : "", part: part, more: "Photos makes a new list of what is in the cloud. Nothing there changes." }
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
                         ["Last looked at", day(s.read)], ["List uploaded there", day(s.made)]].concat(s.pictures ? [["Small pictures left to download", Words.number(s.pictures)]] : [], [where])
    return [["Written by", s.last_error && s.last_error.kind === "writer" ? s.writer : s.writer + " (this computer)"], ["In the cloud", both(s.cloud)], ["Still to upload", both(s.waiting)], ["On this computer", both(s.local)],
            ["Only in the cloud", s.only_cloud ? files(s.only_cloud) + (s.unseen ? "  ·  " + Words.number(s.unseen) + " not on the timeline (photos cloud fetch --all brings them here)" : "") : "Nothing"], ["Last uploaded", day(s.uploaded)], ["Last full check", day(s.verified)]]
        .concat(s.free ? [["Space used here", size(s.here.bytes) + " of " + size(s.limit)]] : [], s.kept ? [["Always kept here", files(s.kept)]] : [], [where])
}

// Where the cloud is, in words: "Storage Box, folder Library", else as rclone has it. place is places.kind's
const KINDS = { storagebox: "Storage Box", sftp: "SFTP", s3: "S3", drive: "Google Drive", onedrive: "OneDrive", dropbox: "Dropbox", webdav: "WebDAV", b2: "Backblaze B2", crypt: "encrypted", local: "this computer" }
function where(s) {
    const folder = s.remote.slice(s.remote.indexOf(":") + 1), named = !["crypt", "local"].includes(s.place) && KINDS[s.place]
    return named ? named + (folder ? ", folder " + folder : "") : s.remote
}

// Keeping the oldest originals only in the cloud: { on, can, note, value: in the switch's place while it can't be turned on, check: the
// cloud has to be checked first, and that can begin now }
function room(s, now) {
    const what = "Keep the oldest photos only in the cloud. They still show in Photos."
    if (s.free || s.uploaded && s.verified) return { on: s.free, can: true, note: what, value: "", check: false }
    const no = (note, value) => ({ on: false, can: false, note: note, value: value, check: false })
    if (now && now.what === "verify") { const part = working(now).part; return no("You can turn this on when the check is done.", part >= 0 ? Math.floor(part * 100) + " %" : "Checking") }
    if (!s.uploaded) return no("You can turn this on when everything is in the cloud.", "Not yet")
    return Object.assign(no(what + " Before this, Photos must check that every file in the cloud is OK. It can take hours.", "Not yet"), { check: !now })
}
