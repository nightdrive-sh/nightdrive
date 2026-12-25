.pragma library
// A place's opening hours now, in words: `hours` as lib/hours.py's read() gives them, `time` how the user has a time written
function words(hours, time) {
    const now = hours.now
    if (!hours.week) return hours.raw
    if (!now) return "Opening hours"
    if (now.always) return "Open 24 hours"
    if (!now.time) return "Closed"
    const at = time(now.time === "24:00" ? "00:00" : now.time), day = now.days >= 7 ? "next " + hours.week[0].day : now.days > 0 ? hours.week[now.days].day : ""
    if (now.open) return "Open until " + (now.days > 1 ? day + " " : "") + at
    return "Closed · opens " + (now.days === 1 ? "tomorrow " : now.days ? day + " " : "") + at
}
