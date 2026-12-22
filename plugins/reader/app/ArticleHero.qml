import QtQuick
import qs
import qs.kit

// The top of an article's first page: its picture across the spread, the kicker (the feed), the headline in the display
// face, the standfirst (the feed's summary, when it isn't the text's own first lines), a grey line of who, when and how
// long, and a rule.
// The columns start under it (ArticleView.qml measures its height). The headline and the standfirst select with the
// text (sel, the view's TextSelect: HeroText.qml).
Column {
    id: hero
    required property QtObject c
    required property QtObject t
    required property var app
    property var story: ({})
    property real pageH: 600
    property bool showStandfirst: true
    property bool showImage: true           // a portrait picture goes in the column instead (ArticleView.qml)
    property bool beside: false             // the picture is at its left (ArticlePicture.qml): the two start level
    property int minutes: 0
    property var sel: null
    spacing: 0

    readonly property bool hasImage: showImage && !!(story && story.image && story.image.w)
    // The day and time the user's way (Settings › Region)
    function when(d) { return Regional.format(d, "long") + " " + Regional.time(Qt.formatTime(d, "hh:mm")) }
    readonly property int headSize: width >= 900 ? 50 : width >= 600 ? 42 : 34

    Image {
        visible: hero.hasImage
        width: hero.width
        height: hero.hasImage ? Math.round(Math.min(hero.pageH * 0.34, hero.width * story.image.h / story.image.w)) : 0
        source: hero.hasImage ? "file://" + hero.story.image.path : ""
        sourceSize.width: Math.min(2400, Math.round(width * 1.5))
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
    }
    Item { width: 1; height: hero.beside ? 0 : hero.hasImage ? 34 : 40 }       // the headline needs air above it, as on a printed page
    Text {
        width: hero.width
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: hero.app.feedName(hero.story.feed).toUpperCase()
        font.family: c.font; font.pixelSize: Theme.size.caption; font.letterSpacing: 1.4; font.weight: Theme.weight.medium
        color: c.primary
    }
    Item { width: 1; height: 16 }
    HeroText {
        id: head
        width: hero.width
        c: hero.c; sel: hero.sel; key: -2
        maxLines: 5
        full: hero.story.title || ""
        font.family: hero.t.display; font.pixelSize: hero.headSize; font.weight: Font.Medium
        lineHeight: 1.12        // a big headline over several lines: 1.04 felt cramped (#5418)
        color: c.title
    }
    Item { width: 1; height: standfirst.visible ? 14 : 0 }
    HeroText {
        id: standfirst
        visible: hero.showStandfirst && full !== ""
        width: Math.min(hero.width, 780)
        c: hero.c; sel: hero.sel; key: -1
        maxLines: 3
        full: hero.story.summary || ""
        font.family: hero.t.text; font.italic: true; font.pixelSize: hero.t.standfirst
        lineHeight: 1.3
        color: c.text
    }
    Item { width: 1; height: 14 }
    Text {
        id: byline
        width: hero.width
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: [hero.story.author || "", hero.story.published ? hero.when(new Date(hero.story.published * 1000)) : "",
               hero.minutes ? hero.minutes + " min read" : ""].filter(x => x).join("  ·  ")
        font.family: c.font; font.pixelSize: Theme.size.caption; color: c.dim
    }
    Item { width: 1; height: 20 }
    Rectangle { width: hero.width; height: 1; color: c.divider }
    Item { width: 1; height: 24 }
}
