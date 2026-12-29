.pragma library
.import "Words.js" as Words
.import "CloudWords.js" as CloudWords
.import "ICloudWords.js" as ICloudWords

// Settings' Overview in words and numbers. s and cloud are `photos cloud status` and CloudWords.state of it, i and icloud the same of
// iCloud (ICloudWords.state); again: Apple asks to sign in again; day(seconds) says when

// What is said first and large: { page, glyph, tone, title, text, part }. What is wrong before what is under way, and that before what is well
function first(s, cloud, i, icloud, day) {
    const all = [["cloud", cloud], ["icloud", icloud]].filter(x => x[1]), bad = all.find(x => x[1].tone === "bad") || all.find(x => x[1].tone === "warn")
    const at = bad || all.find(x => x[1].part !== undefined) || all[0]
    if (!at) return { page: "", glyph: "images", tone: "", title: "Only on this computer", part: undefined,
                      text: "Set up Photos Cloud to keep a copy of your photos in another place. Sign in to iCloud to download photos from your iPhone." }
    const [page, st] = at
    let text = st.part !== undefined && st.note ? st.note : st.more || st.note
    if (page === "cloud" && !st.tone && st.part === undefined && s.uploaded && !s.reads) text += (text ? " " : "") + "Last upload: " + day(s.uploaded) + "."
    if (page === "icloud" && !st.tone && !text) text = ICloudWords.last(i, day)
    return { page: page, glyph: st.glyph, tone: st.tone, title: st.title, text: text, part: st.part }
}

function parted(bytes) { const [n, unit] = CloudWords.size(bytes).split(" "); return { number: n, unit: unit } }

// The large numbers: [{ page, glyph, name, number, unit, note, tone }]. count: the timeline's photos, for a library without a cloud
function tiles(s, cloud, i, icloud, again, count, day) {
    const on = !!s && !!s.remote, known = on && !!s.cloud, out = []
    if (!on || !s.reads) {
        const signed = !!i && i.signed !== "no", wrong = !!icloud && !!icloud.tone
        out.push({ page: "icloud", glyph: "cloud-download", name: "From iCloud", number: signed ? Words.number(i.fetched || 0) : "Off", unit: signed ? (i.fetched === 1 ? "photo" : "photos") : "",
                   note: !signed ? "Not signed in" : again ? "Sign in again" : wrong ? icloud.title : icloud && icloud.part !== undefined ? "Downloading" : !i.setUp ? "Choose which photos" : i.last ? "Checked " + day(i.last.at) : "Nothing downloaded yet",
                   tone: again ? "warn" : wrong ? icloud.tone : "" })
    }
    const left = known && s.waiting ? s.waiting.count : 0, tone = cloud && cloud.tone ? cloud.tone : ""
    out.push(Object.assign({ page: "cloud", glyph: "cloud", name: "In the cloud", tone: tone }, known ? parted(s.cloud.bytes) : { number: on ? "?" : "Off", unit: "" },
                           { note: !on ? "Not set up" : left ? Words.number(left) + " to upload" : tone ? cloud.title : known ? CloudWords.files(s.cloud.count) : "" }))
    const here = known && (s.reads ? s.cached : s.here)
    out.push(Object.assign({ page: "room", glyph: "hard-drive", name: "On this computer", tone: "" }, here ? parted(here.bytes) : { number: Words.number(count), unit: count === 1 ? "photo" : "photos" },
                           { note: !here ? "" : s.reads ? "Photos you have opened" : s.free ? "Limit " + CloudWords.size(s.limit) : s.only_cloud ? Words.number(s.only_cloud) + " only in the cloud" : "Everything is here" }))
    return out
}

// Overview's bars (AppSettingsBars), or null when there is nothing to compare. tone: the cloud's, as what waits only for its turn is no trouble
function bars(s, tone) {
    if (!s || !s.remote || s.reads || !s.cloud) return null
    const fixed = s.cloud_not_photos.bytes, late = s.waiting.bytes, here = s.not_photos.bytes, away = s.only_cloud_bytes
    const rows = [{ name: "Cloud", amount: CloudWords.size(s.cloud.bytes), parts: [{ look: "quiet", value: fixed }, { look: "main", value: s.cloud.bytes - fixed }, { look: tone ? "bad" : "next", value: late }] },
                  { name: "Computer", amount: CloudWords.size(s.here.bytes), parts: [{ look: "quiet", value: here }, { look: "main", value: s.here.bytes - here }, { look: "ghost", value: away }] }]
    const all = Math.max(s.cloud.bytes + late, s.here.bytes + away)
    const has = look => rows.some(r => r.parts.some(p => p.look === look && p.value > 0))
    return !all ? null : { all: all, rows: rows, keys: [["quiet", "Videos and raw files"], ["main", "Photos"], ["ghost", "Only in the cloud"], ["next", "Not uploaded yet"], ["bad", "Not uploaded"]].filter(k => has(k[0])) }
}

// The limit to begin with: the one there is, or where that can't be met, one that leaves about half of the photos here
function limit(s) {
    const fixed = s.not_photos.bytes
    if (s.free || s.limit > fixed) return s.limit
    return Math.ceil((fixed + Math.max(1e9, (s.here.bytes - fixed) / 2)) / 1e10) * 1e10
}
// What a limit would mean: { fixed, stay, go: bytes, low, now: whether some leave this computer }. go has those that have left already
function split(s, limit) {
    const fixed = s.not_photos.bytes, photos = Math.max(0, s.here.bytes - fixed), stay = Math.max(0, Math.min(photos, limit - fixed))
    return { fixed: fixed, stay: stay, go: photos - stay + s.only_cloud_bytes, low: limit < fixed, now: stay < photos }
}
