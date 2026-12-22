import QtQuick
import Quickshell
import qs
import qs.kit
import "Zoom.js" as Z

// The bar over the pages: the file's name and folder, the page ("3 / 12", the number a field to type another into: a
// digit typed anywhere, or ⌘L, starts it), and the zoom: − its percentage +, and whether it follows the window's width
// or shows the whole page; Print (⌘P) and Save a copy (⌘S) at its end. A narrow window drops the folder, then the fit's
// words. While the search is open (⌘F, /), it
// takes the name's place (FindBar.qml).
Item {
    id: root
    required property QtObject c
    required property QtObject doc          // Document.qml
    property int page: 0
    property int count: 0
    property real zoom: 1
    property string fit: "width"
    property bool fitting: true             // the zoom follows the fit (no zoom of its own)
    required property QtObject search       // Search.qml
    property bool searching: false          // the search is open
    readonly property alias find: findBar
    readonly property bool cramped: searching && width < 640
    // A narrow bar's buttons sit closer, or the page's field ran out over the left edge and the name was cut to nothing
    readonly property bool narrow: width < 600
    readonly property int buttonWidth: narrow ? 28 : 36
    property int endRoom: 0                 // kept free at the right end: the sidebar's button over it (shell.qml)
    signal goTo(int index)
    signal zoomIn()
    signal zoomOut()
    signal fitTo(string how)
    signal printDoc()
    signal saveCopy()
    signal done()                           // the page field let go of the keys
    height: 64

    readonly property bool typing: field.activeFocus
    // ⌘L, or a digit typed on the pages: the field takes the keys, holding what was typed so far
    function startTyping(text) {
        // Focus first: the text set while the field follows the page would go when its Binding lets go
        field.forceActiveFocus()
        field.text = text === undefined ? String(page + 1) : text
        if (text === undefined) field.selectAll()
        else field.cursorPosition = field.text.length
    }
    function stopTyping() { field.text = ""; root.done() }

    readonly property string home: Quickshell.env("HOME") || ""
    function tilde(p) { return home && p.startsWith(home) ? "~" + p.slice(home.length) : p }

    FindBar {
        id: findBar
        visible: root.searching
        anchors.left: parent.left; anchors.leftMargin: 16
        anchors.right: tools.left; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        c: root.c
        search: root.search
    }
    Column {
        visible: !root.searching
        anchors.left: parent.left; anchors.leftMargin: 24
        anchors.right: tools.left; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        Text {
            width: parent.width
            elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: root.doc.path ? root.doc.name : "No file open"
            font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
            color: root.doc.path ? root.c.title : root.c.dim
        }
        Text {
            width: parent.width
            visible: !!root.doc.path && root.width > 640
            elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: root.tilde(root.doc.folder)
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.faint
        }
    }

    Row {
        id: tools
        anchors.right: parent.right; anchors.rightMargin: 16 + root.endRoom
        anchors.verticalCenter: parent.verticalCenter
        spacing: root.narrow ? 8 : 14
        visible: root.count > 0

        // The page: its number a field, " / 12" after it
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(44, shown.implicitWidth + 20); height: 30; radius: 7
                color: field.activeFocus ? root.c.raised : "transparent"
                border.color: field.activeFocus ? root.c.primary : root.c.line
                TextInput {
                    id: field
                    anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                    verticalAlignment: TextInput.AlignVCenter
                    horizontalAlignment: TextInput.AlignHCenter
                    clip: true
                    selectByMouse: true
                    validator: RegularExpressionValidator { regularExpression: /[0-9]{0,6}/ }
                    font.family: root.c.font; font.pixelSize: Theme.size.text; font.features: { "tnum": 1 }
                    color: Z.typedPage(text, root.count) >= 0 || !text ? root.c.title : root.c.danger
                    selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
                    // Not typing: the page in sight
                    Binding on text { when: !field.activeFocus; value: String(root.page + 1) }
                    Keys.onPressed: e => {
                        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                            const i = Z.typedPage(field.text, root.count)
                            if (i >= 0) { root.goTo(i); root.stopTyping() }
                            e.accepted = true
                        } else if (e.key === Qt.Key_Escape) {
                            root.stopTyping(); e.accepted = true
                        }
                    }
                    onActiveFocusChanged: if (!activeFocus && text !== String(root.page + 1)) text = String(root.page + 1)
                }
                // Its width follows the longest number the document has
                Text { id: shown; visible: false; text: String(root.count); font: field.font }
                HoverHandler { cursorShape: Qt.IBeamCursor }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "/ " + root.count
                font.family: root.c.font; font.pixelSize: Theme.size.text; font.features: { "tnum": 1 }
                color: root.c.dim
            }
        }

        // − 125 % +; a narrow bar leaves the zoom's room to the search while it is open
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            visible: !root.cramped
            AppHeaderButton {
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: root.buttonWidth
                c: root.c; glyph: "minus"; tip: "Smaller"; keys: "⌘−"; tipAlign: "right"
                onClicked: root.zoomOut()
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: 54
                horizontalAlignment: Text.AlignHCenter
                text: Z.percent(root.zoom)
                font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                color: root.c.dim
            }
            AppHeaderButton {
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: root.buttonWidth
                c: root.c; glyph: "plus"; tip: "Larger"; keys: "⌘+"; tipAlign: "right"
                onClicked: root.zoomIn()
            }
        }

        // What the zoom follows: picked while it does, neither once ⌘+ ⌘− or a pinch set a zoom of its own
        AppSegments {
            anchors.verticalCenter: parent.verticalCenter
            visible: !root.cramped
            c: root.c
            compact: root.width < 720
            tipAlign: "right"
            current: !root.fitting ? -1 : root.fit === "page" ? 1 : 0
            options: [
                { label: "Width", glyph: "move-horizontal", tip: "Fit the width", keys: root.fit === "width" ? "⌘0" : "z" },
                { label: "Page", glyph: "file", tip: "Show the whole page", keys: root.fit === "page" ? "⌘0" : "z" }]
            onPicked: i => root.fitTo(i === 1 ? "page" : "width")
        }

        // What can be done with the file: printed, or a copy saved (Mail's attachment is a temporary file)
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            visible: !root.cramped
            AppHeaderButton {
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: root.buttonWidth
                c: root.c; glyph: "printer"; tip: "Print"; keys: "⌘P"; tipAlign: "right"
                onClicked: root.printDoc()
            }
            AppHeaderButton {
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: root.buttonWidth
                c: root.c; glyph: "download"; tip: "Save a copy"; keys: "⌘S"; tipAlign: "right"
                onClicked: root.saveCopy()
            }
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.c.divider }
}
