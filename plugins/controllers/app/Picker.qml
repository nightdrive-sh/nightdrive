import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Actions.js" as Actions

// The picked control's pane: its name and signal, what it does now and where that stands, and every action it can have,
// by group, with a search. The keys are in the search while picking (start()): ↑ ↓ go through the list, ⏎ picks,
// Esc goes back to the drawing.
Rectangle {
    id: root
    required property QtObject c
    required property var store
    required property var device
    property var control: null          // the device file's
    property bool under: false          // below the drawing (a narrow window), not at its right
    readonly property bool typing: field.activeFocus
    readonly property int side: under ? c.pad + 16 : 18
    signal chosen(var action)           // "" for none, null for the one it came with
    signal gone()                       // the keys go back to the drawing

    readonly property string action: control ? store.action(device.id, control.id) : ""
    readonly property var entry: control ? store.entry(device.id, control.id) : null
    readonly property var live: control && store.held(device.id) && (store.live[device.id].pads || {})[control.id] || null
    readonly property bool run: !!entry && entry.action === "claude.run"
    readonly property var rows: control ? Actions.choices(Object.assign({}, control, { action: action }), store.kinds, store.things, field.text) : []
    property int at: 0
    // Another control, or its action changed, starts from the action it has; other words, from the first that matches. The
    // same list read anew (Home Assistant's answer came) keeps the row that is lit, so ⏎ gives the one that was seen
    readonly property string key: device.id + "." + (control ? control.id : "")
    onKeyChanged: field.text = ""
    property string shownFor: ""
    property string shownText: ""
    property var lit                    // the lit row's action
    onRowsChanged: {
        const now = key + (typing ? "" : " " + action), fresh = shownFor.split(" ")[0] !== key || !typing && now !== shownFor || field.text !== shownText
        shownFor = now
        shownText = field.text
        const i = fresh ? -1 : rows.findIndex(r => r.action === lit)
        if (i >= 0) light(i)
        else if (field.text) light(0)
        else home()
    }
    function light(i) { at = i; lit = rows[i] ? rows[i].action : undefined }
    function home() {
        light(Math.max(0, rows.findIndex(r => r.action === action)))
        Qt.callLater(() => list.positionViewAtIndex(root.at, ListView.Center))
    }
    function start() { field.forceActiveFocus() }
    function move(d) {
        if (!rows.length) return
        light(Math.max(0, Math.min(rows.length - 1, at + d)))
        list.positionViewAtIndex(at, ListView.Contain)
    }
    function pick(i) {
        const r = rows[i]
        if (!r) return
        field.text = ""
        chosen(r.action)
        home()
    }
    // What a row's thing is at now
    function now(row) {
        if (!row || !row.action) return ""
        const [kind, target] = Actions.split(row.action), level = store.levels[row.action]
        if (level !== undefined) return level + " %"
        const t = target ? store.things[target] : null
        return kind === "ha.toggle" && t ? (t.on ? "On" : "Off") : ""
    }

    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55)
    Rectangle { width: root.under ? parent.width : 1; height: root.under ? 1 : parent.height; color: root.c.divider }

    ColumnLayout {
        anchors { fill: parent; leftMargin: root.side; rightMargin: root.side; topMargin: root.under ? 14 : root.c.top - 4 }
        spacing: 0
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: root.control ? root.control.name : ""
            font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
            color: root.c.title
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.topMargin: 2
            elide: Text.ElideRight
            text: root.control ? root.control.signal : ""
            font.family: root.c.mono; font.pixelSize: Theme.size.small
            color: root.c.dim
        }

        // What it does now
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 14
            implicitHeight: 54
            radius: root.c.radius
            color: root.c.sel
            Text {
                id: glyph
                textFormat: Text.PlainText
                x: 13; anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(root.entry ? root.entry.icon : "circle-slash")
                font.family: Icons.familyLight; font.pixelSize: 18
                color: root.c.accent
            }
            Column {
                anchors { left: glyph.right; leftMargin: 12; right: value.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                Text {
                    textFormat: Text.PlainText
                    width: parent.width; elide: Text.ElideRight
                    text: root.entry ? root.entry.name : "No action"
                    font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                    color: root.c.title
                }
                Text {
                    textFormat: Text.PlainText
                    width: parent.width; elide: Text.ElideRight
                    text: !root.entry ? "Rules can still use its signal" : root.live && root.live.name ? root.live.name
                          : root.entry.area || root.entry.group
                    font.family: root.c.font; font.pixelSize: Theme.size.small
                    color: root.c.dim
                }
            }
            Text {
                id: value
                textFormat: Text.PlainText
                anchors { right: parent.right; rightMargin: 13; verticalCenter: parent.verticalCenter }
                text: root.run ? (root.live ? (Actions.STATES[root.live.state] || ["", ""])[1] : "") : root.now(root.entry)
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                font.features: { "tnum": 1 }
                color: root.run && root.live ? Actions.light(root.live) : root.c.accent
            }
        }
        Rectangle {
            readonly property var level: root.entry ? root.store.levels[root.entry.action] : undefined
            visible: level !== undefined
            Layout.fillWidth: true
            Layout.topMargin: 10
            Layout.leftMargin: 2; Layout.rightMargin: 2
            implicitHeight: 4; radius: 2
            color: root.c.line
            Rectangle { width: parent.width * (parent.level || 0) / 100; height: parent.height; radius: 2; color: root.c.primary }
        }
        Text {
            textFormat: Text.PlainText
            visible: root.run || !!root.control && !!root.control.springs
            Layout.fillWidth: true
            Layout.topMargin: 10
            Layout.leftMargin: 2
            wrapMode: Text.WordWrap
            lineHeight: 1.2
            text: root.run ? "Lit as the run's state, and a press opens it. Each such pad takes the next run."
                  : "It springs back to its middle, so it can't set a level. Rules can use its signal."
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.dim
        }
        Flow {
            visible: root.run
            Layout.fillWidth: true
            Layout.topMargin: 8
            Layout.leftMargin: 2
            spacing: 12
            Repeater {
                model: Actions.LEGEND
                Row {
                    required property var modelData
                    spacing: 6
                    Rectangle { width: 9; height: 9; radius: 3; anchors.verticalCenter: parent.verticalCenter; color: parent.modelData[0] }
                    Text { textFormat: Text.PlainText; text: parent.modelData[1]; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim }
                }
            }
        }

        Rectangle {
            visible: !root.control || !root.control.springs
            Layout.fillWidth: true
            Layout.topMargin: 14
            implicitHeight: 36
            radius: 9
            color: "transparent"
            border.color: root.typing ? root.c.primary : root.c.line
            AppSearchField {
                id: field
                c: root.c
                reach: 3
                anchors { fill: parent; leftMargin: 11; rightMargin: 11; topMargin: 3; bottomMargin: 3 }
                placeholder: "Search actions"
                onReturnPressed: root.pick(root.at)
                onDownPressed: root.move(1)
                onEscapePressed: { text = ""; root.gone() }
            }
        }
        ListView {
            id: list
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.topMargin: 8
            Layout.leftMargin: -8; Layout.rightMargin: -8
            clip: true
            bottomMargin: 14
            model: root.rows
            currentIndex: root.at
            highlightMoveDuration: 0
            delegate: PickerRow {
                picker: root
                now: root.now(modelData)
                onClicked: root.pick(index)
            }
            footer: AppEmpty {
                // Home Assistant's silence is said where its lights would be, and only for a control that could have them
                readonly property string why: !root.store.homeAsked ? "" : root.store.homeError === "none"
                    ? "Lights and scenes come here once Home Assistant is set up (Install › Recommended)." : root.store.homeError
                visible: text !== ""
                height: visible ? implicitHeight + 24 : 0
                x: 10; topPadding: 12
                room: list.width - 20; most: 1000
                c: root.c
                size: Theme.size.small
                text: !root.rows.length && field.text ? "Nothing it can do matches." : why
            }
        }
    }
}
