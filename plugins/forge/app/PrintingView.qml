import QtQuick
import qs
import qs.kit

// What is being printed, on a page of its own while it is: the camera, or without one the print's picture,
// beside it when it is ready, the layer, the heat and how far it is, and over them Pause and Stop. In a narrow window the
// numbers are under the picture.
Item {
    id: view
    required property QtObject c
    required property var store
    required property var actions
    required property var camera
    readonly property var s: store.printer
    readonly property var item: s.project ? store.find(s.project) : null
    readonly property bool paused: s.state === "paused"
    readonly property bool stacked: width < 620
    readonly property int edge: c.pad + 16

    AppPageHeader {
        id: head
        width: parent.width
        c: view.c
        title: view.s.name || "Printing"
        subtitle: [view.paused ? "Paused" : "Printing"].concat(view.s.models ? [view.s.models + " models"] : view.s.copies ? [view.store.copies(view.s.copies)] : [],
                  view.s.material ? [view.store.materialName(view.s.material)] : []).join("  ·  ")
        AppButton {
            c: view.c; large: true; strong: view.paused; compact: view.width < 460
            glyph: view.paused ? "play" : "pause"; label: view.paused ? "Go on" : "Pause"
            tip: view.paused ? "Go on with it" : "Pause the print"; keys: "Space"
            enabled: !view.store.busy
            onClicked: view.actions.pauseOrGo()
        }
        AppButton {
            c: view.c; large: true; compact: view.width < 460
            glyph: "square"; label: "Stop"; tip: "Stop it for good"; keys: "⇧S"
            onClicked: view.actions.askStop()
        }
    }
    CameraView {
        id: stage
        x: view.edge; anchors.top: head.bottom; anchors.topMargin: 18
        width: view.stacked ? parent.width - 2 * x : parent.width - side.width - 2 * x - 28
        height: view.stacked ? Math.min(width * ratio, (parent.height - y) * 0.5) : Math.min(width * ratio, parent.height - y - 24)
        c: view.c
        camera: view.camera
        picture: view.item && view.item.picture || ""
    }

    component Number: Column {
        property string value
        property string what
        visible: value !== ""
        width: view.stacked ? (side.width - 20) / 2 : side.width
        spacing: 2
        Text {
            width: parent.width; elide: Text.ElideRight
            text: parent.value
            font.family: view.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.medium; font.features: { "tnum": 1 }
            color: view.c.title
        }
        Text { width: parent.width; elide: Text.ElideRight; text: parent.what; font.family: view.c.font; font.pixelSize: Theme.size.small; color: view.c.dim }
    }
    function heat(t) { return Math.round(t.actual) + (t.target && Math.abs(t.actual - t.target) > 3 ? " / " + Math.round(t.target) : "") + " °C" }
    Column {
        id: side
        x: view.stacked ? view.edge : parent.width - width - view.edge
        y: view.stacked ? stage.y + stage.height + 18 : stage.y
        width: view.stacked ? parent.width - 2 * view.edge : Math.min(240, view.width * 0.3)
        spacing: 18
        Column {
            width: parent.width
            spacing: 8
            AppProgress { width: parent.width; implicitHeight: 6; c: view.c; value: (view.s.progress || 0) / 100; tint: view.paused ? view.c.dim : view.c.primary }
            Text { text: Math.round(view.s.progress || 0) + " %"; font.family: view.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }; color: view.c.dim }
        }
        Flow {
            width: parent.width
            spacing: view.stacked ? 14 : 18
            Number {
                readonly property bool known: view.s.left !== null && view.s.left !== undefined
                value: known ? view.store.duration(view.s.left) : "…"
                what: !known ? "working out the time" : view.paused ? "left" : "left  ·  ready " + view.store.ready(view.s.left)
            }
            Number { value: view.s.layers ? view.s.layer + " / " + view.s.layers : ""; what: "layers" }
            Number { value: view.s.nozzle ? view.heat(view.s.nozzle) : ""; what: "nozzle" }
            Number { value: view.s.bed ? view.heat(view.s.bed) : ""; what: "bed" }
        }
    }
}
