import QtQuick
import qs
import qs.kit

// One print before it is printed: the bed with its copies (ModelView), and beside it what there is to choose,
// what Forge changed to make it print, what it takes, and Print. In a narrow window the bed is over the choices, which
// scroll; Print stays in sight. The choices themselves are Draft.qml's, the keys WindowKeys.qml's.
Item {
    id: page
    required property QtObject c
    required property var store
    required property var draft
    required property var actions
    property string leftOver: ""                // of a plate just made: the models that had no room on it
    signal back()
    readonly property bool several: item !== null && !!item.parts && item.parts.length > 0      // a plate of them (#4585)
    readonly property var item: draft.item
    readonly property var row: store.find(draft.printId)        // its name, which may change under the page
    readonly property bool stacked: width < 620
    readonly property int sideWidth: Math.min(360, Math.max(300, width * 0.38))

    // Which model of a zip: at its button, or from m
    function pickModel() {
        if (!item || item.models.length < 2) return
        models.open(modelButton, item.models.map(m => ({ text: m, glyph: "box", detail: m === draft.model ? "chosen" : "" })))
    }

    function lookAgain() { if (view.item) view.item.reset() }

    AppPageHeader {
        id: head
        width: parent.width
        c: page.c
        title: page.row ? page.row.name : ""
        subtitle: page.item ? [page.several ? page.store.amount(page.item, 1) : page.draft.model, page.item.size.map(n => Math.round(n)).join(" × ") + " mm"].join("  ·  ") : ""
        AppIconButton { c: page.c; glyph: "pencil"; tip: "Rename"; keys: "r"; tipAlign: "right"; onClicked: page.actions.rename(page.row) }
        AppIconButton { c: page.c; glyph: "trash-2"; tip: "To the trash"; keys: "d"; tipAlign: "right"; onClicked: page.actions.trash(page.row) }
    }
    AppIconButton {
        x: head.indent - width - 4        // in the page's margin, so the name starts where the library's does
        y: head.nameItem.y + (head.nameItem.height - height) / 2
        c: page.c; glyph: "arrow-left"; glyphSize: 16; tip: "Back"; keys: "h"
        onClicked: page.back()
    }

    // --- The bed ---
    Item {
        id: stage
        anchors.left: parent.left; anchors.top: head.bottom; anchors.topMargin: 12
        width: page.stacked ? parent.width : parent.width - page.sideWidth
        height: page.stacked ? Math.max(150, (parent.height - y) * 0.36) : parent.height - y
        clip: true
        Loader {
            id: view
            anchors.fill: parent
            Component.onCompleted: setSource("ModelView.qml", { c: page.c })
        }
        Binding { target: view.item; when: view.status === Loader.Ready; property: "mesh"; value: page.item && page.item.mesh || "" }
        Binding { target: view.item; when: view.status === Loader.Ready; property: "size"; value: page.item ? page.item.size : [0, 0, 0] }
        Binding { target: view.item; when: view.status === Loader.Ready; property: "layout"; value: page.draft.layout }
        // Without QtQuick3D, or a model it can't read: the library's picture
        Image {
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) * 0.7; height: width
            visible: view.status === Loader.Error || view.item && view.item.failed
            source: visible && page.item && page.item.picture ? "file://" + page.item.picture : ""
            fillMode: Image.PreserveAspectFit; asynchronous: true
        }
        Text {
            anchors.left: parent.left; anchors.leftMargin: page.c.pad + 16
            anchors.bottom: parent.bottom; anchors.bottomMargin: page.stacked ? 4 : 20
            width: parent.width - 2 * x
            elide: Text.ElideRight
            text: page.draft.layout ? [page.store.amount(page.item, page.draft.copies) + " on the bed"]
                .concat(page.stacked || view.status !== Loader.Ready ? [] : ["drag to turn, scroll to zoom"]).join("  ·  ") : ""
            font.family: page.c.font; font.pixelSize: Theme.size.small
            color: page.c.faint
        }
    }
    Rectangle { visible: !page.stacked; x: stage.width; anchors.top: stage.top; anchors.bottom: parent.bottom; width: 1; color: page.c.divider }

    // --- The choices ---
    component Head: Text {
        font.family: page.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: page.c.dim
    }
    Item {
        id: side
        readonly property int pad: page.stacked ? head.indent : 20
        x: page.stacked ? 0 : stage.width + 1
        y: page.stacked ? stage.y + stage.height + 8 : stage.y
        width: parent.width - x
        height: parent.height - y

        Flickable {
            id: flick
            TouchScroll { view: flick }
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: foot.top
            contentHeight: choices.height + 16
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            Column {
                id: choices
                x: side.pad; width: side.width - 2 * side.pad
                spacing: 10
                Head { text: "Material" }
                MaterialList {
                    width: parent.width
                    c: page.c; store: page.store
                    current: page.draft.material
                    onPicked: id => page.draft.setMaterial(id)
                }
                Item { width: 1; height: 4 }
                Head { text: page.several ? "Models" : "Copies" }
                Repeater {
                    model: page.several ? page.item.parts : []
                    Text {
                        required property var modelData
                        width: choices.width
                        elide: Text.ElideRight; textFormat: Text.PlainText
                        text: modelData.name + (modelData.copies > 1 ? " × " + modelData.copies : "")
                        font.family: page.c.font; font.pixelSize: Theme.size.body; color: page.c.text
                    }
                }
                Text {
                    visible: page.several && page.leftOver !== ""
                    width: choices.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: "Left for the next plate: " + page.leftOver
                    font.family: page.c.font; font.pixelSize: Theme.size.body; color: page.c.primary
                }
                Row {
                    visible: !page.several
                    spacing: 12
                    Stepper { c: page.c; value: page.draft.copies; to: page.draft.most; onChanged: n => page.draft.setCopies(n) }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: page.item ? (page.draft.most === 1 ? "only one fits" : "up to " + page.draft.most) : ""
                        font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.dim
                    }
                }
                Item { width: 1; height: 4; visible: modelHead.visible }
                Head { id: modelHead; visible: page.item !== null && page.item.models.length > 1; text: "Model" }
                AppButton {
                    id: modelButton
                    visible: modelHead.visible
                    c: page.c; glyph: "box"; label: page.draft.model; maxWidth: choices.width
                    tip: "Another of its models"; keys: "m"; tipAlign: "left"
                    onClicked: page.pickModel()
                }
                // What was done to make it print, and what the slicer says of it
                Item { width: 1; height: 4; visible: notes.count > 0 }
                Head { visible: notes.count > 0; text: "Made ready to print" }
                Repeater {
                    id: notes
                    model: page.item ? page.item.changes.concat(page.item.estimate ? page.item.estimate.warnings : []) : []
                    Text {
                        required property string modelData
                        width: choices.width
                        wrapMode: Text.Wrap; textFormat: Text.PlainText; lineHeight: 1.2
                        text: modelData
                        font.family: page.c.font; font.pixelSize: Theme.size.body; color: page.c.text
                    }
                }
            }
        }

        Column {
            id: foot
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.leftMargin: side.pad; anchors.rightMargin: side.pad; anchors.bottomMargin: page.stacked ? 14 : 20
            topPadding: 10
            spacing: 12
            Estimate { width: parent.width; c: page.c; store: page.store; draft: page.draft }
            AppButton {
                width: parent.width
                c: page.c; large: true; strong: true
                glyph: "printer"; label: page.actions.sending ? "Sending…" : page.store.printing ? "The printer is busy" : "Print"; cap: enabled ? "⏎" : ""
                enabled: !page.store.printing && !page.actions.sending && page.item !== null
                onClicked: page.actions.printIt(page.row, page.draft)
            }
        }
    }

    AppMenu {
        id: models
        c: page.c
        title: "Which model to print"
        search: (page.item ? page.item.models.length : 0) > 8
        onPicked: item => page.draft.setModel(item.text)
    }
}
