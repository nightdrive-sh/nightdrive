import QtQuick
import qs
import qs.kit

// Search: a podcast by its name, maker or topic in Apple's directory, a moment after the typing stops, or a feed's
// address pasted as it is. A row leads to the podcast's page; its button subscribes at once.
Item {
    id: root
    required property QtObject c
    required property var win
    readonly property var store: win.store
    property int index: -1
    property bool active: false             // the keys are in the rows
    signal picked(int i)
    property real indent: 0
    readonly property alias field: field
    readonly property alias list: list
    readonly property var rows: field.text.trim() && store.found ? store.found.map(p => Object.assign({}, p, { subscribed: store.podcasts.some(s => s.id === p.id) })) : []
    readonly property bool address: /^(https?|feed|itpc|pcast|podcast):\/*[^\s]+\.[^\s]+$/i.test(field.text.trim())
    readonly property var topics: ["News", "Comedy", "History", "Science", "Technology", "True crime", "Games", "Culture", "Business", "Sport"]
    function look() {
        soon.stop()
        const words = field.text.trim()
        if (address) { store.find(""); win.openFeed(words) }
        else store.find(words)
    }
    Timer { id: soon; interval: 600; onTriggered: if (!root.address) root.look() }

    Rectangle {
        id: box
        x: root.indent
        width: Math.min(560, root.width - 2 * root.indent); height: 42
        radius: 10
        color: root.c.raised
        border.color: field.activeFocus ? root.c.primary : root.c.line
        AppSearchField {
            id: field
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14
            c: root.c
            placeholder: "A podcast, a maker, a topic, or a feed’s address"
            onEdited: { if (text.trim()) soon.restart(); else root.look() }
            onReturnPressed: root.look()
        }
    }
    Flow {
        visible: !field.text.trim()
        x: root.indent; anchors.top: box.bottom; anchors.topMargin: 16
        width: Math.min(620, root.width - 2 * root.indent)
        spacing: 8
        Repeater {
            model: root.topics
            delegate: AppButton {
                required property string modelData
                c: root.c; label: modelData
                onClicked: { field.text = modelData; root.look() }
            }
        }
    }
    AppEmpty {
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height * 0.3
        c: root.c
        danger: root.store.trouble !== ""
        visible: field.text.trim() !== "" && !root.rows.length
        title: root.address ? "A feed’s address" : root.store.searching || soon.running ? "Searching…" : root.store.trouble ? "The search didn’t work" : "No podcast by that name"
        text: root.address ? "⏎ shows the podcast" : root.store.searching || soon.running ? "" : root.store.trouble
    }
    ListView {
        id: list
        TouchScroll { view: list }
        anchors { left: parent.left; right: parent.right; top: box.bottom; topMargin: 14; bottom: parent.bottom }
        anchors.leftMargin: root.indent - root.c.rowPad; anchors.rightMargin: root.indent - root.c.rowPad
        clip: true
        spacing: 1
        bottomMargin: 20
        model: root.rows
        currentIndex: root.index
        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            width: list.width; height: 66
            selected: root.index === index
            active: root.active
            Item {
                x: root.c.rowPad; width: get.x - x - 12; height: parent.height
                TapHandler { onTapped: { root.picked(row.index); root.win.openPodcast(row.modelData) } }
                Cover { id: art; anchors.verticalCenter: parent.verticalCenter; c: root.c; covers: root.win.covers; url: row.modelData.image; size: 48 }
                Column {
                    anchors.left: art.right; anchors.leftMargin: 14; anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Text {
                        width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: row.modelData.title
                        font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                        color: root.c.title
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: [row.modelData.author, row.modelData.genre].filter(w => w).join(" · ")
                        font.family: root.c.font; font.pixelSize: Theme.size.body
                        color: root.c.dim
                    }
                }
            }
            AppButton {
                id: get
                anchors.right: parent.right; anchors.rightMargin: root.c.rowPad
                anchors.verticalCenter: parent.verticalCenter
                c: root.c; large: true     // a page's size, as on the podcast's own page and the other apps' (#5896)
                compact: root.width < 520
                strong: !row.modelData.subscribed
                glyph: row.modelData.subscribed ? "check" : "plus"
                label: row.modelData.subscribed ? "Subscribed" : "Subscribe"
                tip: row.modelData.subscribed ? "Unsubscribe" : compact ? "Subscribe" : ""
                onClicked: root.win.acts.subscribe(row.modelData)
            }
        }
    }
}
