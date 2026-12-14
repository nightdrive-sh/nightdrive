import QtQuick

// The button that brings an app's Claude (ClaudeChat) beside its work: the robot in the window's top right corner, in
// every app that has one (Jari, #5131), as Tasks' for the Project Manager. While the pane shows it is in the pane's
// heading, lit, in the same corner. The app shows it where there is a Claude and the pane is hidden (visible), last in
// its page's buttons, and gives its own tip ("Arrange the pages with Claude"). asks: Claude waits for an answer there.
AppButton {
    property bool asks: false
    large: true
    glyph: "bot"
    label: asks ? "Claude asks" : ""
    strong: asks
    tip: "Ask Claude"
    keys: "⌘J"
    tipAlign: "right"
}
