import QtQuick
import qs

// A chapter's opening in a book (BookView.qml): the book's title small in the theme's colour, the chapter's name in the
// display face, and a short rule; the text starts under it. A part's title page (a name with no text of its own, "Part
// One") is the name alone, larger, a third of the way down the page.
Column {
    id: hero
    required property QtObject c
    required property QtObject t
    property string book: ""
    property string title: ""
    property bool titlePage: false
    property real pageH: 600
    property var sel: null                  // the pages' TextSelect: the chapter's name selects with its text
    spacing: 0

    Item { width: 1; height: hero.titlePage ? Math.round(hero.pageH * 0.3) : 56 }
    Text {
        width: hero.width
        horizontalAlignment: hero.titlePage ? Text.AlignHCenter : Text.AlignLeft
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: hero.book.toUpperCase()
        font.family: c.font; font.pixelSize: Theme.size.caption; font.letterSpacing: 1.4; font.weight: Theme.weight.medium
        color: c.primary
    }
    Item { width: 1; height: 16 }
    HeroText {
        width: hero.width
        horizontalAlignment: hero.titlePage ? TextEdit.AlignHCenter : TextEdit.AlignLeft
        c: hero.c; sel: hero.sel; key: -1
        maxLines: 4
        full: hero.title
        font.family: hero.t.display; font.weight: Font.Medium
        font.pixelSize: hero.titlePage ? (hero.width >= 900 ? 60 : 46) : (hero.width >= 900 ? 46 : 38)
        lineHeight: 1.12        // a big headline over several lines: 1.04 felt cramped (#5418)
        color: c.title
    }
    Item { width: 1; height: 24 }
    Rectangle {
        x: hero.titlePage ? Math.round((hero.width - width) / 2) : 0
        width: 56; height: 2; radius: 1; color: c.primary
    }
    Item { width: 1; height: 34 }
}
