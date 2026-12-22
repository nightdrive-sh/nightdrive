import QtQuick

// A page header's glyph-only button (Back, Rename, Search; #5682): the size of the header's pills (AppButton large, 36)
// and of ClaudeButton beside it, its glyph as theirs, so every app's header reads the same and a new one picks no
// numbers. Built by hand from AppIconButton (26, a row's or a list head's size) they came out small and in five sizes.
// picked is a toggle that holds (a panel shown): a round ground, as the pill's. In AppPageHeader it is centred with the
// rest by itself; in a header of the app's own, centre it. headerglyph_test.py keeps AppIconButton out of the headers.
AppIconButton {
    readonly property bool headerGlyph: true    // AppPageHeader tells by it whether its buttons are bare glyphs
    implicitWidth: 36; implicitHeight: 36; radius: height / 2
    glyphSize: 18
}
