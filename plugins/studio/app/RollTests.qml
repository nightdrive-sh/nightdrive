import QtQuick

// The roll's checks over IPC (shell.qml), in beats and keys rather than pixels: the box from (t0, key0) to (t1, key1),
// let go or not (a picture of it being drawn), a Shift drag's repeat, an ⌥ click's chord at (t, key), and a drag of the
// note at (t, key) to (t1, key1). Through the roll's own functions, as the mouse goes; out of PianoRoll.qml for its size.
QtObject {
    required property Item roll

    function testBox(t0, key0, t1, key1, done) {
        roll.boxBegin(t0 * roll.ppb, roll.yOf(key0))
        roll.boxTo(t1 * roll.ppb, roll.yOf(key1))
        if (done) roll.boxEnd()
    }
    // A Shift drag on key's row from beat t0 to t1 (#5326), let go or not
    function testRepeat(t0, t1, key, done) {
        if (roll.drums || roll.mode !== "") return false
        roll.sel = []
        roll.repeatBegin(t0 * roll.ppb, roll.yOf(key))
        roll.repeatTo(t1 * roll.ppb)
        if (done) roll.repeatEnd()
        return true
    }
    function testChord(t, key) {
        const i = roll.drawChord(roll.snapDown(t), key)
        if (i >= 0) roll.hear(roll.work[i].key, roll.work[i].fx)
        return i >= 0
    }
    function testDrag(t, key, t1, key1) {
        const i = roll.noteAt(t * roll.ppb + 1, roll.yOf(key))
        if (i < 0 || roll.sel.indexOf(i) < 0) return false
        const y1 = roll.yOf(key1)
        roll.moveBegin(i, t * roll.ppb + 1, roll.yOf(key))
        roll.moveTo(t1 * roll.ppb + 1, y1)
        roll.moveEnd()
        return true
    }
}
