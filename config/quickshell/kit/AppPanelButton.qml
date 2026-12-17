import QtQuick
import qs

// A panel's answer button (Create, Restore, Cancel) as the apps' own panels write it: keys as a list (["Ctrl",
// "Enter"]), the word, strong for the one Return gives. Since #4962 it is the kit's large pill AppButton with its keys
// as a cap after the word (Save [Ctrl ⏎]), as AppConfirm's, AppPrompt's and Files' Print panel's answers are, so every
// app's panel has today's look without each being rewritten. A new panel can use AppButton { large; panelAnswer; cap }
// directly; this stays for the panels that have it. One whose only key is Esc (Cancel, Close) is quiet, as AppPrompt's
// and AppConfirm's Cancel. An Item around the button rather than an AppButton itself: AppButton's own keys is its tip's
// string, and this keys a list.
Item {
    id: root
    required property QtObject c
    property var keys: []               // "Ctrl", "Shift", "Enter", "Esc", "Del", a letter
    property string label
    property string glyph: ""
    property bool strong: false
    readonly property bool panelAnswer: true     // how AppPanel finds the answers to keep in sight under its scrolling column
    readonly property alias hovered: button.hovered
    // KeyCap's words: Enter and Shift as their symbols, several keys joined by "+" so names stay apart (Ctrl+⏎ → Ctrl ⏎)
    readonly property string cap: keys.map(k => k === "Enter" ? "⏎" : k === "Shift" ? "⇧" : k).join("+")
    signal clicked()
    implicitWidth: button.implicitWidth; implicitHeight: button.implicitHeight
    AppButton {
        id: button
        anchors.fill: parent
        c: root.c; large: true; strong: root.strong
        quiet: !root.strong && root.keys.length === 1 && root.keys[0] === "Esc"
        glyph: root.glyph; label: root.label; cap: root.cap
        onClicked: root.clicked()
    }
}
