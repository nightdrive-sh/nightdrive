.pragma library

// Whether a text is too unbroken to wrap at words (Doc.qml). Qt looks for a word's end again for each line the word
// fills, so a word costs its length squared: one of 400 000 characters (a one-line base64 or minified JSON file) took
// 3.4 s for each key typed, where 20 000 takes some 10 ms.
const LONGEST = 20000

// Looks back from where a word that long would end: a space on the way says where the next may start. So ordinary
// text is read in a few places only, quick enough for each key.
function unbroken(text) {
    let start = 0
    while (start + LONGEST <= text.length) {
        let i = start + LONGEST - 1
        while (i >= start && !isSpace(text.charCodeAt(i))) i--
        if (i < start) return true
        start = i + 1
    }
    return false
}
function isSpace(code) { return code === 32 || code === 10 || code === 9 || code === 13 }
