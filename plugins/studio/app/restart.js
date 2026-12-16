.pragma library
// How soon the window starts an engine that ended again (Engine.qml, #5317): at once-ish (base) after one that ran a
// while, and twice as long after each that ended soon after it started, up to a minute. An engine that keeps ending (its
// sound output opens but never plays, say) then doesn't stop the song, save it and relight a Launchkey every few seconds.

// An engine that ran this long counts as one that worked: the next ending starts the wait over
var SETTLED_MS = 30000
var MOST_MS = 60000

// The wait before starting it again, and the count of quick endings in a row after this one
function next(baseMs, livedMs, quick) {
    var q = livedMs < SETTLED_MS ? quick + 1 : 0
    return { delay: Math.min(MOST_MS, baseMs * Math.pow(2, Math.max(0, q - 1))), quick: q }
}
