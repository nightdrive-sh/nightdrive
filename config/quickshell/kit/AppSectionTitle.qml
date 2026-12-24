import QtQuick
import qs

// The title over a group of rows on a page or in a menu (AppMenu's sections, Settings' Output): small capitals in the
// theme's colour, apart from the rows at a glance. A sidebar's is AppNavSection, which is faint.
Text {
    required property QtObject c
    textFormat: Text.PlainText
    color: c.primary
    font.family: c.font; font.pixelSize: Theme.size.caption
    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.6
}
