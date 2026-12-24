import QtQuick
import QtQuick.Window
import "Wordmarks.js" as Wordmarks

// The app's name at the top of its sidebar, with the block cursor of Nightdrive's wordmark after it: "Mail█". Tasks'
// wordmark (#3885): the monospace, bold, drawn a little closer, as its wide cells look loose at this size. pixelSize
// makes it a heading of a window of its own (Welcome to Nightdrive); the cursor grows with it. As high as its text, so
// a sidebar can put the text's top where it wants it (AppLook.logoTop). NativeRendering (#3978): Qt Quick's default
// distance-field text drew this bold monospace soft, with colour fringes at the edges on Wayland; the font's own outlines,
// hinted and antialiased as fontconfig says (as GTK and browsers draw), are crisp. It never scales or animates, which is
// where native glyphs would look worse. logo (#3978): a name listed in Wordmarks.js is drawn from its SVG instead,
// outlined from the same font as Nightdrive's own logo is (logo/app_wordmark.py, at 17 px), scaled to pixelSize at the
// SVG's own width and in the Text's height, so the line stays as high and its top where it was; any other name (a
// Notes folder, another plugin's app) stays text. The Text stays, unseen, for that height.
Row {
    id: root
    required property QtObject c
    property string text
    property int pixelSize: c.logoSize      // AppLook's, every app's; only a heading (Welcome's 24, Games' growing one) is another
    property url logo: Wordmarks.files[text] ? Qt.resolvedUrl("wordmarks/" + Wordmarks.files[text]) : ""
    spacing: Math.round(pixelSize / 4)
    Text {
        id: name
        textFormat: Text.PlainText
        visible: root.logo == ""
        anchors.verticalCenter: parent.verticalCenter
        text: root.text; color: root.c.title
        renderType: Text.NativeRendering
        font.family: root.c.mono; font.pixelSize: root.pixelSize; font.weight: Font.Bold
        font.letterSpacing: -0.8 * root.pixelSize / 17
    }
    // The SVG's own size at 17 px, from Wordmarks.js: an Image's implicit size on a fractional scale (1.5) came in the
    // rounded-up ratio's pixels, and the logo a third too big (#3977)
    readonly property var natural: Wordmarks.sizes[text] || [0, 0]
    // Rasterised at the screen's pixel density: an SVG Image is drawn at its sourceSize, which is otherwise 1×
    Image {
        visible: root.logo != ""
        anchors.verticalCenter: parent.verticalCenter
        width: root.natural[0] * root.pixelSize / 17
        height: Math.max(name.implicitHeight, root.natural[1] * root.pixelSize / 17)
        source: root.logo
        fillMode: Image.PreserveAspectFit
        sourceSize: Qt.size(Math.ceil(width * Screen.devicePixelRatio), Math.ceil(height * Screen.devicePixelRatio))
    }
    Rectangle { width: Math.round(root.pixelSize * 7 / 13); height: Math.round(root.pixelSize * 14 / 13); color: root.c.primary; anchors.verticalCenter: parent.verticalCenter }
}
