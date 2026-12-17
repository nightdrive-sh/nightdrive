import QtQuick
import qs
import qs.kit

// Curated's New list asks first, as it costs a few minutes of the Claude plan: the question over the window, where its
// line has room to wrap (on the header row beside the title it was cut short). The kit's AppConfirm (#4969): its large
// pill answers with their keys as caps, Make it strong with sparkles. Enter or Make it makes the list, Esc, Cancel or a
// click outside doesn't. The window shows it (visible) and takes the keys back on answered().
AppConfirm {
    question: "A new Curated list?"
    detail: "Claude picks new albums for you in a few minutes, on your Claude plan. It runs on its own: you can close the window, and the list shows up here when it's ready."
    action: "Make it"
    glyph: "sparkles"
}
