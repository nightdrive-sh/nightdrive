import QtQuick
import qs
import qs.kit

// How all of it stands, first and large on a page: a glyph, a line, a few words more, how far it is, and what the user can do (put inside)
AppSettingsStop {
    id: root
    holders: [buttons]
    implicitHeight: words.height
    property string glyph
    property string title
    property string text
    property string tone: ""                // AppSettingsGlyph's
    property var part: undefined            // AppSettingsRow's
    default property alias acts: buttons.data
    AppSettingsGlyph { id: mark; c: root.c; beside: name; glyph: root.glyph; tone: root.tone; calm: root.c.primary; font.pixelSize: 34 }
    Column {
        id: words
        x: 52; width: parent.width - x
        spacing: 5
        Text { id: name; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: root.title; font.family: root.c.font; font.pixelSize: Theme.size.display; font.weight: Theme.weight.demibold; color: root.c.title }
        AppSettingsText { visible: text !== ""; c: root.c; font.pixelSize: Theme.size.body; text: root.text }
        Item { width: 1; height: 3; visible: far.visible }
        AppProgress { id: far; width: parent.width; visible: root.part !== undefined; c: root.c; busy: visible && root.part < 0; value: visible ? Math.max(0, root.part) : 0 }
        // By its height: a Row hidden while it is empty would hide its buttons too, and never be shown again
        Item { width: 1; height: buttons.width > 0 ? buttons.height + 8 : 0; Row { id: buttons; y: 8; spacing: 8 } }
    }
}
