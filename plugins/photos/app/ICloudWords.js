.pragma library
.import "Words.js" as Words
.import "CloudWords.js" as CloudWords

// How fetching from iCloud stands, in words: for the settings and the sidebar's row. s is `photos icloud status --json`, now what is
// under way (lib/cloud/progress.py's file) or null

// { glyph, tone: "" | "warn" | "bad", title, note (short), more (whole sentences), part: -1 while something is under way }.
// null before it is known, and while signed out with nothing chosen
function state(s, now) {
    if (!s || s.signed === "no" && !s.setUp && !s.trouble) return null
    if (now) return working(now)
    if (s.signed === "expired") return { glyph: "cloud-alert", tone: "warn", title: "Sign in to iCloud again", note: "New photos wait there",
                                         more: "Apple asks for it every few months. Until then new photos stay in iCloud." }
    if (s.trouble) return { glyph: "cloud-alert", tone: s.trouble.kind === "network" || s.trouble.kind === "apple" ? "warn" : "bad", title: title(s.trouble.kind),
                            note: "Click to see", more: s.trouble.text + (s.auto ? " It is tried again by itself." : "") }
    if (s.signed === "no") return { glyph: "cloud-off", tone: "", title: "Signed out of iCloud", note: "", more: "" }
    if (s.failed.length) return { glyph: "cloud-alert", tone: "warn", title: Words.photos(s.failed.length) + " can’t come", note: "The others are here",
                                  more: "The others are here. These are tried again at each fetch:" }
    if (!s.setUp) return { glyph: "cloud", tone: "", title: "Signed in to iCloud", note: "", more: "" }
    if (!s.auto) return { glyph: "cloud-off", tone: "", title: "New photos don’t come by themselves", note: "", more: "" }
    if (s.hold) return { glyph: "cloud-off", tone: "", title: s.hold === "metered" ? "Waits for Wi-Fi" : "Waits to be online", note: "",
                         more: s.hold === "metered" ? "This network is metered, as a phone’s is. Fetch Now fetches all the same." : "New photos come once this computer is online." }
    if (!s.last) return { glyph: "cloud", tone: "", title: "Nothing fetched yet", note: "", more: "" }
    return { glyph: "cloud-check", tone: "", title: "Up to date", note: "", more: "" }
}
function title(kind) {
    return { full: "This computer’s disk is full", network: "Can’t reach iCloud", apple: "iCloud doesn’t answer as it should", denied: "iCloud can’t be read",
             library: "Your photos can’t be read", install: "icloudpd can’t be installed" }[kind] || "Fetching from iCloud has stopped"
}
function working(now) {
    if (now.what === "look") return { glyph: "cloud", tone: "", title: "Looking through iCloud", note: now.done ? found(now) : "", more: "", part: -1 }
    return { glyph: "cloud-download", tone: "", title: "Fetching from iCloud", note: now.done || now.bytes ? found(now) : "", more: "", part: -1 }
}
function found(now) { return Words.photos(now.done || 0) + "  ·  " + CloudWords.size(now.bytes || 0) }

// The sidebar's: only what needs the user, and photos on their way. The timer's look that finds nothing says nothing
function row(s, now) {
    const st = state(s, now)
    if (!st) return null
    if (now) return now.what !== "look" && (now.done || now.bytes) ? st : null
    return st.tone ? st : null
}

// What a look before the first fetch found: { text, short: whether the disk has no room for it }. SPARE is what fetch.py leaves free
const SPARE = 2e9
function looked(got) {
    const here = got.known ? " " + Words.photos(got.known) + (got.known === 1 ? " is" : " are") + " here already." : ""
    const text = got.photos ? Words.photos(got.photos) + " would come, " + CloudWords.size(got.bytes) + "." + here + " This disk has " + CloudWords.size(got.free) + " free."
                            : "Nothing to fetch now." + here + " Photos added from now on will come."
    return { text: text, short: got.photos > 0 && got.bytes + SPARE > got.free }
}
// How often new photos are looked for, minutes
function every(n) { return n === 60 ? "once an hour" : "every " + n + " minutes" }
// What came of a fetch that has just ended: { text, bad, signIn: only signing in again helps }
function fetched(s) {
    const some = s.came ? Words.photos(s.came) + " came from iCloud. " : ""         // before it was cut short
    if (s.signed === "expired") return { text: some + "Apple asks to sign in again", bad: true, signIn: true }
    if (s.trouble) return { text: some + s.trouble.text, bad: true }
    const n = s.last ? s.last.photos : 0
    return { text: (n ? Words.photos(n) + " came from iCloud" : "Nothing new in iCloud") + (s.failed.length ? ", " + Words.photos(s.failed.length) + " can’t come" : ""), bad: s.failed.length > 0 }
}
// What the last fetch that went well brought, and all of them together
function came(s) { return (s.last.photos ? Words.photos(s.last.photos) + " came" : "nothing new") + (s.fetched ? "  ·  " + Words.photos(s.fetched) + " in all" : "") }
