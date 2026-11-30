import QtQuick
import QtQuick.Window

// The app's name at the top of its sidebar, with the block cursor of Nightdrive's wordmark after it: "Mail█". Tasks'
// wordmark (#3885): the monospace, bold, drawn a little closer, as its wide cells look loose at this size. pixelSize
// makes it a heading of a window of its own (Welcome to Nightdrive); the cursor grows with it. As high as its text, so
// a sidebar can put the text's top where it wants it (AppSidebar.titleY). NativeRendering (#3978): Qt Quick's default
// distance-field text drew this bold monospace soft, with colour fringes at the edges on Wayland; the font's own outlines,
// hinted and antialiased as fontconfig says (as GTK and browsers draw), are crisp. It never scales or animates, which is
// where native glyphs would look worse. logo (#3978): the name already outlined into an SVG, as Nightdrive's own logo
// is (logo/app_wordmark.py, made at 17 px), drawn from its curves at its own width (its font may be another: Tasks'
// is Inter) and the Text's height, so the line stays as high and its top where it was; the Text stays, unseen, for that.
Row {
    id: root
    required property QtObject c
    property string text
    property int pixelSize: 17
    property url logo
    spacing: Math.round(pixelSize / 4)
    Text {
        id: name
        visible: root.logo == ""
        anchors.verticalCenter: parent.verticalCenter
        text: root.text; color: root.c.title
        renderType: Text.NativeRendering
        font.family: root.c.mono; font.pixelSize: root.pixelSize; font.weight: Font.Bold
        font.letterSpacing: -0.8 * root.pixelSize / 17
    }
    // The SVG's own size, read once at 1× (a logo's Image can't: its sourceSize changes its implicit size)
    Image { id: natural; visible: false; source: root.logo }
    // Rasterised at the screen's pixel density: an SVG Image is drawn at its sourceSize, which is otherwise 1×
    Image {
        visible: root.logo != ""
        anchors.verticalCenter: parent.verticalCenter
        width: natural.implicitWidth * root.pixelSize / 17
        height: Math.max(name.implicitHeight, natural.implicitHeight * root.pixelSize / 17)
        source: root.logo
        fillMode: Image.PreserveAspectFit
        sourceSize: Qt.size(Math.ceil(width * Screen.devicePixelRatio), Math.ceil(height * Screen.devicePixelRatio))
    }
    Rectangle { width: Math.round(root.pixelSize * 7 / 13); height: Math.round(root.pixelSize * 14 / 13); color: root.c.primary; anchors.verticalCenter: parent.verticalCenter }
}
