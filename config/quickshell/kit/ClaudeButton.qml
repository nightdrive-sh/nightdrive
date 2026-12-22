import QtQuick
import qs

// The button that brings an app's Claude (ClaudeChat) beside its work: the robot in the window's top right corner, in
// every app that has one (#5131), as Tasks' for the Project Manager. While the pane shows it is in the pane's
// heading, lit, in the same corner. The app shows it where there is a Claude and the pane is hidden (visible), last in
// its page's buttons, and gives its own tip ("Arrange the pages with Claude"). asks: Claude waits for an answer there.
// bare: a glyph among bare glyphs (AppHeaderButton), without the pill's ground, which stood out there (#5168, #5433);
// AppPageHeader says it by itself, a header of the app's own sets it (Files). Asking, it is the lit pill all the same.
AppButton {
    property bool asks: false
    property bool bare: !!parent && parent.bareGlyphs === true
    readonly property bool robot: true      // neither pill nor glyph where AppPageHeader looks at the others
    large: true
    quiet: bare && !asks
    glyphSize: labelShown ? wordGlyph : bare ? 20 : 18      // the robot is drawn smaller in its box than the glyphs beside it
    glyphFamily: bare ? Icons.family : Icons.familyLight
    glyphColor: bare && !hovered ? c.dim : c.text           // AppHeaderButton's
    glyph: "bot"
    label: asks ? "Claude asks" : ""
    strong: asks
    tip: "Ask Claude"
    keys: "⌘J"
    tipAlign: "right"
}
