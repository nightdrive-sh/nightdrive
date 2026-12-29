import QtQuick
import qs
import qs.kit

// A row of Settings, as Nightdrive's own Settings has them: a glyph, what it is and a line about it, and at the right what changes it
// (what is put inside: a switch, a choice, a button). Where that would leave the words too narrow, it goes under them. below: what is
// under the words, a field (AppSettingsField) or what opens in the row. ⏎ on it does what its control does (AppSettingsStop)
AppSettingsStop {
    id: root
    property string glyph
    property string title
    property string note
    property string tone: ""                // "warn" or "bad": AppSettingsGlyph's
    property bool titleMono: false          // a file's name
    property var part: undefined            // how far it is (0–1), -1 when that can't be told; undefined: nothing is under way
    default property alias end: ends.data
    property alias below: under.data
    readonly property bool stacked: ends.width > 100 && width - words.x - ends.width - 14 < 190
    holders: [ends, under]
    bleed: 0

    Column {
        width: parent.width
        topPadding: 9; bottomPadding: 9
        Item {
            width: parent.width
            height: root.stacked ? words.height + 8 + ends.height : Math.max(words.height, ends.height)
            AppSettingsGlyph { c: root.c; beside: name; begins: words.y; glyph: root.glyph; tone: root.tone }
            Column {
                id: words
                x: 33
                y: root.stacked ? 0 : (parent.height - height) / 2
                width: parent.width - x - (root.stacked || !ends.width ? 0 : ends.width + 14)
                spacing: 2
                Text {
                    id: name
                    width: parent.width
                    textFormat: Text.PlainText
                    wrapMode: root.titleMono ? Text.NoWrap : Text.Wrap
                    elide: root.titleMono ? Text.ElideMiddle : Text.ElideNone
                    text: root.title
                    font.family: root.titleMono ? root.c.mono : root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium; color: root.c.text
                }
                AppSettingsText { visible: text !== ""; c: root.c; text: root.note }
            }
            Row {
                id: ends
                x: root.stacked ? words.x : parent.width - width
                y: root.stacked ? words.height + 8 : (parent.height - height) / 2
                spacing: 10
            }
        }
        Item { visible: root.part !== undefined; width: parent.width; height: 14; AppProgress { y: 10; width: parent.width; c: root.c; busy: root.part !== undefined && root.part < 0; value: Math.max(0, root.part || 0) } }
        // By its height, as what is in it may be hidden: a Column hidden for that would keep it so
        Item { width: parent.width; height: under.height > 0 ? under.height + 10 : 0; Column { id: under; y: 10; width: parent.width; spacing: 14 } }
    }
}
