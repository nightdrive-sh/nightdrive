import QtQuick

// Reader's type: Newsreader (Production Type, OFL; fonts/), cut at its display size for headlines and its text size for
// reading, loaded from the plugin's folder so nothing is installed. The small print (sources, times, page numbers)
// stays the desktop's JetBrains Mono. scale is the reader's text size (⌘+ ⌘−), kept in settings.json.
QtObject {
    id: t
    property real scale: 1.0
    readonly property var scales: [0.85, 0.92, 1.0, 1.08, 1.17, 1.27, 1.38]

    property FontLoader displayMedium: FontLoader { source: "fonts/NewsreaderDisplay-Medium.ttf" }
    property FontLoader displayBold: FontLoader { source: "fonts/NewsreaderDisplay-SemiBold.ttf" }
    property FontLoader textRegular: FontLoader { source: "fonts/NewsreaderText-Regular.ttf" }
    property FontLoader textBold: FontLoader { source: "fonts/NewsreaderText-SemiBold.ttf" }
    property FontLoader textItalic: FontLoader { source: "fonts/NewsreaderText-Italic.ttf" }

    // The families as the loaders name them; the weight and italic pick the file
    readonly property string display: displayMedium.status === FontLoader.Ready ? displayMedium.name : "serif"
    readonly property string text: textRegular.status === FontLoader.Ready ? textRegular.name : "serif"

    // The article's sizes. Every block's lines are a whole number of its line height, so a page breaks between lines
    // (Paginate.js) and the two columns of a spread keep the same baseline grid.
    readonly property int body: Math.round(19 * scale)
    readonly property int bodyLine: Math.round(body * 1.58)
    readonly property int sub: Math.round(25 * scale)          // a heading inside the text
    readonly property int subLine: Math.round(sub * 1.24)
    readonly property int quote: Math.round(21 * scale)
    readonly property int quoteLine: Math.round(quote * 1.5)
    readonly property int caption: 12
    readonly property int captionLine: 18
    readonly property int pre: Math.round(14 * scale)
    readonly property int preLine: Math.round(pre * 1.55)
    readonly property int standfirst: Math.round(22 * scale)

    function bigger() { step(1) }
    function smaller() { step(-1) }
    function step(d) {
        let i = 0
        while (i < scales.length - 1 && scales[i] < scale - 0.001) i++
        scale = scales[Math.max(0, Math.min(scales.length - 1, i + d))]
    }
}
