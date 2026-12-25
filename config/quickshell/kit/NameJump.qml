import QtQuick
import "KeyTokens.js" as Tokens

// ⌥ + a letter in a list (AppKeys' nameAt, #5748), as Finder and GTK jump by a letter typed: to the first name that starts
// with it, and pressed again to the next one, round from the last to the first. Letters typed within a moment of each other
// are one start: r e p goes to Report past Readme. A start no name has moves nothing.
QtObject {
    id: root
    property var nameAt: null           // i => the row's name
    property int count: 0
    property int index: -1
    signal found(int index)

    readonly property int within: 800   // ms from one letter to the next of the same start
    property string typed: ""
    property double at: 0
    property int go: 0                  // the test's go it was typed in (KeyTokens.together)
    property int left: -1               // the row picked then: another one now (j, a click) ends the start
    property bool stepping: false       // the same letter again: the next one begins a new start, not a longer one

    // One form for a letter: a Mac's disk writes ä as a and its dots
    function plain(s) { return String(s || "").normalize("NFC").toLowerCase() }

    function letter(ch) {
        const now = Date.now(), soon = now - at < within || Tokens.together > 0 && Tokens.together === go
        const going = soon && index === left, again = going && ch === typed
        typed = going && !again && !stepping ? typed + ch : ch
        at = now
        go = Tokens.together
        left = index
        stepping = again
        const starts = i => plain(nameAt(i)).startsWith(typed)
        const here = index >= 0 && index < count && starts(index)
        if (here && typed.length > 1) return        // still the one a longer start means
        for (let n = 0; n < count; n++) {
            const i = here ? (index + 1 + n) % count : n
            if (starts(i)) { if (i !== index) found(i); left = index; return }
        }
    }
}
