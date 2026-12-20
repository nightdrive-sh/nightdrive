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
    property var preview: null                  // Preview: the model alone, full screen (f)
    signal back()
    signal leave()                              // the copies field is done: the keys back to the window
    signal change()                             // the fields of one made from a template
    property bool claudeButton: false           // Claude can talk about it, and isn't beside it (#5403)
    property bool asks: false                   // Claude waits for an answer there
    signal toClaude()
    signal history(var h)                       // its prints in History (#5442); h: the one to pick there, or null
    signal editMaterial(string id)              // its values for every print (MaterialPanel, #5491)
    signal materialMenu(string id, Item row, point pos)     // its row's menu (MaterialMenu, #5526)
    function openMaterialMenu() { materialList.openMenu(page.draft.material) }
    function toHistory() { if (printed.visible) page.history(null) }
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

    function lookAgain() { stage.reset() }
    function enlarge() { stage.enlarge() }

    AppPageHeader {
        id: head
        // The back arrow before it has room of its own (PageBack); beside the choices it is the bed's alone, as they
        // run the window's height (#4848)
        x: backButton.room; width: (page.stacked ? parent.width : parent.width - page.sideWidth) - x
        c: page.c
        title: page.row ? page.row.name : ""
        subtitle: page.item ? [page.several ? page.store.amount(page.item, 1) : page.draft.model, page.item.size.map(n => Math.round(n)).join(" × ") + " mm"].join("  ·  ") : ""
        // 18 as the full-screen square beside them, whose bare corners read smaller at the kit's 14: all four look one
        // size (#5466)
        AppIconButton { c: page.c; glyph: "pencil"; glyphSize: 18; tip: "Rename"; keys: "r"; tipAlign: "right"; onClicked: page.actions.rename(page.row) }
        AppIconButton { c: page.c; glyph: "trash-2"; glyphSize: 18; tip: "To the trash"; keys: "d"; tipAlign: "right"; onClicked: page.actions.trash(page.row) }
        AppIconButton {
            c: page.c; visible: page.preview !== null && stage.shows
            glyph: "maximize"; glyphSize: 18; tip: "Full screen: the model alone"; keys: "f"; tipAlign: "right"
            onClicked: stage.enlarge()
        }
        // Last: the window's corner, as in every app (#5131); a glyph as its neighbours (#5433)
        ClaudeIconButton { c: page.c; visible: page.claudeButton; asks: page.asks; tip: "Talk about it with Claude"; onClicked: page.toClaude() }
    }
    PageBack { id: backButton; c: page.c; head: head; keys: "h"; onClicked: page.back() }

    // --- The bed ---
    Stage {
        id: stage
        anchors.left: parent.left; anchors.top: head.bottom; anchors.topMargin: 12
        width: page.stacked ? parent.width : parent.width - page.sideWidth
        height: page.stacked ? Math.max(150, (parent.height - y) * 0.36) : parent.height - y
        c: page.c
        mesh: page.item && page.item.mesh || ""
        size: page.item ? page.item.size : [0, 0, 0]
        layout: page.draft.layout
        picture: page.item && page.item.picture || ""
        preview: page.preview
        Text {
            anchors.left: parent.left; anchors.leftMargin: page.c.pad + 16
            anchors.bottom: parent.bottom; anchors.bottomMargin: page.stacked ? 4 : 20
            width: parent.width - 2 * x
            elide: Text.ElideRight
            text: page.draft.layout ? [page.store.amount(page.item, page.draft.copies) + " on the bed"]
                .concat(page.stacked || !stage.in3d ? [] : ["drag to turn, scroll to zoom"]).join("  ·  ") : ""
            font.family: page.c.font; font.pixelSize: Theme.size.small
            color: page.c.faint
        }
    }
    Rectangle { visible: !page.stacked; x: stage.width; anchors.top: parent.top; anchors.bottom: parent.bottom; width: 1; color: page.c.divider }

    // --- The choices ---
    component Head: Text {
        font.family: page.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: page.c.dim
    }
    Item {
        id: side
        readonly property int pad: page.stacked ? head.indent : 20
        x: page.stacked ? 0 : stage.width + 1
        y: page.stacked ? stage.y + stage.height + 8 : 0
        width: parent.width - x
        height: parent.height - y

        Flickable {
            id: flick
            TouchScroll { view: flick }
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: foot.top
            anchors.topMargin: page.stacked ? 0 : stage.y     // the choices begin level with the bed
            contentHeight: choices.height + 16
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            Column {
                id: choices
                x: side.pad; width: side.width - 2 * side.pad
                spacing: 10
                Head { text: "Material" }
                MaterialList {
                    id: materialList
                    // Out of the column by its rows' inset: side.pad (20, or head.indent stacked) leaves room, so the
                    // flickable's clip doesn't cut the highlight in a narrow window either
                    x: -inset; width: parent.width + 2 * inset
                    c: page.c; store: page.store
                    current: page.draft.material
                    onPicked: id => page.draft.setMaterial(id)
                    onMenu: (id, row, pos) => page.materialMenu(id, row, pos)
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
                    // The kit's stepper (#4927): typed, ↑ ↓ in it, or − +; a number in the range is taken as it is typed,
                    // and + - on the page (WindowKeys) change it from there. ⏎ and Esc give the keys back to the window.
                    AppStepper {
                        id: copiesField
                        c: page.c
                        width: 120
                        to: page.draft.most
                        text: page.draft.copies
                        onValueChanged: if (ok && value !== page.draft.copies) page.draft.setCopies(value)
                        // Left with a number out of the range or none, it would show what isn't printed: held to the
                        // range and taken, or the count put back
                        function settle() {
                            if (/^\d+$/.test(text.trim())) { set(read); if (value !== page.draft.copies) page.draft.setCopies(value) }
                            else text = page.draft.copies
                        }
                        input.onActiveFocusChanged: if (!input.activeFocus) settle()
                        onAccepted: { settle(); page.leave() }
                        onEscaped: { text = page.draft.copies; page.leave() }
                        Connections {
                            target: page.draft
                            function onCopiesChanged() { if (copiesField.value !== page.draft.copies) copiesField.text = page.draft.copies }
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: page.item ? (page.draft.most === 1 ? "only one fits" : "up to " + page.draft.most) : ""
                        font.family: page.c.font; font.pixelSize: Theme.size.small; color: page.c.dim
                    }
                }
                Item { width: 1; height: 4; visible: !page.several }
                MoreChoices { visible: !page.several; width: choices.width; c: page.c; draft: page.draft }
                // What isn't its default, Claude's "this print only" among it (#5491)
                Item { width: 1; height: 4; visible: tuned.visible }
                TunedList { id: tuned; width: choices.width; c: page.c; store: page.store; draft: page.draft }
                Item { width: 1; height: 4; visible: modelHead.visible }
                Head { id: modelHead; visible: page.item !== null && page.item.models.length > 1; text: "Model" }
                AppButton {
                    id: modelButton
                    visible: modelHead.visible
                    c: page.c; glyph: "box"; label: page.draft.model; maxWidth: choices.width
                    tip: "Another of its models"; keys: "m"; tipAlign: "left"
                    onClicked: page.pickModel()
                }
                // Made from a template: its text and sizes can be changed
                Item { width: 1; height: 4; visible: templateButton.visible }
                Head { visible: templateButton.visible; text: "Made from a template" }
                AppButton {
                    id: templateButton
                    visible: page.item !== null && !!page.item.template
                    c: page.c; glyph: "sliders-horizontal"; label: "Change its text or sizes"; maxWidth: choices.width
                    tip: "Back to its fields"; keys: "e"; tipAlign: "left"
                    onClicked: page.change()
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
                // Its own prints, a few, and the rest in History; none for a model never printed
                Item { width: 1; height: 4; visible: printed.visible }
                PrintedList {
                    id: printed
                    width: choices.width
                    c: page.c; store: page.store
                    printId: page.draft.printId
                    active: page.visible
                    onAll: h => page.history(h)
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
                glyph: "printer"; label: page.actions.sending ? "Sending…" : page.store.printing ? "The printer is busy" : page.store.waiting ? "A print waits" : "Print"; cap: enabled ? "⏎" : ""
                enabled: !page.store.printing && !page.store.waiting && !page.actions.sending && page.item !== null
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
