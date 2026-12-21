import QtQuick
import qs
import qs.kit

// The Feeds page's foot: how much the cache keeps for reading offline (#5580). Every new story's text and pictures
// are fetched with it (lib/offline.py), the oldest going first past these days or this size; saved stories and those
// in Read later always stay. Kept in settings.json as offlineDays and offlineMB, which lib/offline.py reads.
Column {
    id: lim
    required property QtObject c
    required property var app               // the window: settings, setting()
    readonly property var days: [7, 14, 30, 45]         // 45: as long as a story stays in the list (store.KEEP_DAYS)
    readonly property var sizes: [250, 500, 1000, 2000, 5000]
    readonly property int dayNow: app.settings.offlineDays || 30        // lib/offline.py's DAYS and MB
    readonly property int mbNow: app.settings.offlineMB || 1000
    spacing: 10

    Text {
        text: "Kept for reading offline"
        font.family: lim.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
        color: lim.c.title
    }
    Text {
        width: lim.width
        wrapMode: Text.WordWrap
        text: "Each new story's text and pictures are fetched with it, so they open without a network. "
              + "The oldest go first past these days or this size; saved stories and Read later's always stay."
        font.family: lim.c.font; font.pixelSize: Theme.size.small
        color: lim.c.dim
    }
    Flow {
        width: lim.width
        spacing: 12
        AppSegments {
            c: lim.c
            options: lim.days.map(d => ({ label: d + " days", tip: "Kept " + d + " days at most" }))
            current: Math.max(0, lim.days.indexOf(lim.dayNow))
            onPicked: i => lim.app.setting("offlineDays", lim.days[i])
        }
        AppSegments {
            c: lim.c
            options: lim.sizes.map(m => ({ label: m >= 1000 ? m / 1000 + " GB" : m + " MB", tip: "At most " + (m >= 1000 ? m / 1000 + " GB" : m + " MB") }))
            current: Math.max(0, lim.sizes.indexOf(lim.mbNow))
            onPicked: i => lim.app.setting("offlineMB", lim.sizes[i])
        }
    }
}
