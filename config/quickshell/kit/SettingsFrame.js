.pragma library

// The AppSettings an item is in, or null: its rows and fields tell it what a click picked, and give it the keys back
function of(item) {
    for (let p = item; p; p = p.parent) if (p.settingsFrame === true) return p
    return null
}
