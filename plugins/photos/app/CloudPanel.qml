import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords
import "Words.js" as Words

// Photos Cloud in detail, from the sidebar's row or `photos cloud show`: what is under way, how much is where, what is wrong and
// why, and what can be done about it
AppPanel {
    id: root
    required property var cloud             // Cloud.qml
    signal closed()
    signal settingsAsked()
    signal takeOverAsked()
    signal deletedAsked(int count, string key)      // those gone at once: they were deleted
    visible: false
    cardWidth: 680
    spacing: 20
    function open() { cloud.refresh(); visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }
    readonly property var s: cloud.on && !cloud.status.error ? cloud.status : null
    readonly property var state: cloud.state
    readonly property bool idle: cloud.now === null && !cloud.busy
    readonly property bool lost: cloud.on && (!!cloud.status.error && cloud.status.error.kind === "state" || !!s && !s.reads && !!s.last_error && s.last_error.kind === "state" || unread && cloud.status.ended.what === "rebuild")
    readonly property bool overtaken: !!s && !s.reads && !!s.last_error && s.last_error.kind === "writer"
    readonly property bool unread: cloud.on && !!cloud.status.ended && cloud.status.ended.kind === "unread"
    onOutsideTapped: close()
    Keys.onPressed: e => {
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier) && e.key !== Qt.Key_Comma) return
        if (e.key === Qt.Key_Escape) close()
        else if (e.key === Qt.Key_Comma) settingsAsked()
        else if (e.text === "u" && upload.visible) upload.clicked()
        else if (e.text === "u" && look.visible) look.clicked()
        else if (e.text === "c" && check.visible) check.clicked()
        else return
        e.accepted = true
    }
    function day(seconds) {
        if (!seconds) return "Never"
        const d = new Date(seconds * 1000), two = n => String(n).padStart(2, "0")
        return Regional.format(d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()), "medium") + ", " + Regional.time(two(d.getHours()) + ":" + two(d.getMinutes()))
    }

    Row {
        width: parent.width
        spacing: 14
        Text {
            id: glyph
            textFormat: Text.PlainText
            text: Icons.g(root.state ? root.state.glyph : "cloud"); font.family: Icons.familyLight; font.pixelSize: 26
            color: !root.state ? root.c.dim : root.state.tone === "bad" ? root.c.danger : root.state.tone === "warn" ? Theme.caution : root.c.primary
        }
        Column {
            width: parent.width - glyph.width - parent.spacing
            spacing: 6
            Text {
                width: parent.width; wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.state ? root.state.title + (root.cloud.now && root.state.note ? "  ·  " + root.state.note : "") : "Photos Cloud"
                font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold; color: root.c.title
            }
            TextEdit {
                width: parent.width; wrapMode: TextEdit.Wrap
                visible: text !== ""
                readOnly: true; selectByMouse: true; activeFocusOnPress: false
                textFormat: TextEdit.PlainText
                text: root.state ? root.state.more : ""
                font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            }
            AppProgress {
                width: parent.width
                visible: !!root.state && root.state.part !== undefined
                c: root.c
                busy: visible && root.state.part < 0
                value: visible ? root.state.part : 0
            }
        }
    }

    AppButton {
        visible: !!root.s && root.s.held > 0 && root.idle
        c: root.c; large: true
        glyph: "trash-2"; label: "They Were Deleted…"
        onClicked: root.deletedAsked(root.s.held, root.s.held_key)
    }
    // Another computer has taken it over since
    AppButton {
        visible: root.overtaken && root.idle
        c: root.c; large: true
        glyph: "eye"; label: "Only Look at It from Here"
        onClicked: root.cloud.setUp(root.cloud.status.remote, () => {})
    }
    AppButton {
        visible: root.lost && root.idle
        c: root.c; large: true
        glyph: "refresh-cw"; label: "Read It Again from the Cloud"
        onClicked: root.cloud.start("rebuild")
    }

    // What couldn't go, or come back as it was
    Column {
        id: wrong
        readonly property var rows: CloudWords.troubles(root.s)
        readonly property int most: 40
        width: parent.width
        visible: rows.length > 0
        spacing: 10
        Repeater {
            model: wrong.rows.slice(0, wrong.most)
            Column {
                id: row
                required property var modelData
                width: wrong.width
                spacing: 2
                Text {
                    width: parent.width; elide: Text.ElideMiddle
                    textFormat: Text.PlainText
                    text: row.modelData.file
                    font.family: root.c.mono; font.pixelSize: Theme.size.small; color: root.c.text
                }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: row.modelData.why
                    font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
                }
            }
        }
        Text {
            visible: wrong.rows.length > wrong.most
            textFormat: Text.PlainText
            text: "and " + Words.number(wrong.rows.length - wrong.most) + " more (photos cloud in a terminal has them all)"
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
        }
    }

    Grid {
        id: facts
        visible: root.s !== null
        width: parent.width
        columns: width < 380 ? 1 : 2
        columnSpacing: 20
        rowSpacing: 14
        readonly property var rows: CloudWords.facts(root.s, root.day)
        Repeater {
            model: facts.rows
            Column {
                id: fact
                required property var modelData
                width: facts.columns === 1 ? facts.width : (facts.width - facts.columnSpacing) / 2
                spacing: 3
                Text {
                    textFormat: Text.PlainText
                    text: fact.modelData[0]
                    font.family: root.c.font; font.pixelSize: Theme.size.caption; color: root.c.faint
                }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: fact.modelData[1]
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
                }
            }
        }
    }

    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; panelAnswer: true; quiet: true; label: "Close"; cap: "Esc"; onClicked: root.close() }
        AppButton { id: upload; c: root.c; large: true; visible: root.s !== null && !root.cloud.reads && root.idle; glyph: "cloud-upload"; label: "Upload Now"; cap: "u"; onClicked: root.cloud.start("upload") }
        AppButton { id: check; c: root.c; large: true; visible: root.s !== null && !root.cloud.reads && root.idle && root.s.cloud.count > 0; glyph: "cloud-check"; label: "Check the Cloud"; cap: "c"; onClicked: root.cloud.start("verify") }
        AppButton { id: look; c: root.c; large: true; visible: root.cloud.reads && root.idle; glyph: "refresh-cw"; label: "Look for New Photos"; cap: "u"; onClicked: root.cloud.start("refresh") }
        AppButton { c: root.c; large: true; visible: root.cloud.reads && root.idle; glyph: "cloud-upload"; label: "Write It from Here…"; onClicked: root.takeOverAsked() }
        AppButton { c: root.c; large: true; glyph: "settings"; label: "Settings"; onClicked: root.settingsAsked() }
    }
}
