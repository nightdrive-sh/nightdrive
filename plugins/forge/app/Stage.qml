import QtQuick
import qs.kit

// The bed in 3D (ModelView) on a page, for a print (ModelPage) and for a template being filled in (TemplatePage). Without
// QtQuick3D, or for a model it can't read, the library's picture if there is one.
Item {
    id: root
    required property QtObject c
    property string mesh: ""
    property var size: [0, 0, 0]
    property var layout: null
    property string picture: ""
    property bool steady: false             // the same thing changing as it is typed: it stays looked at from where it was
    property bool bare: false               // the models alone, no bed: the full-screen preview's (Preview)
    property var preview: null              // Preview: the button that opens it, and f on the page (enlarge)
    readonly property bool in3d: view.status === Loader.Ready
    function reset() { if (view.item) view.item.reset() }
    function fly(forward, side, up) { if (view.item) view.item.fly(forward, side, up) }
    function turn(yawBy, pitchBy) { if (view.item) view.item.turn(yawBy, pitchBy) }
    readonly property real reach: in3d ? view.item.reach : 0
    readonly property bool shows: in3d && !view.item.failed && mesh !== ""
    // Full screen: the models alone (#4846); without QtQuick3D there is nothing to show there
    function enlarge() { if (preview && shows) preview.open(root) }
    clip: true
    Loader {
        id: view
        anchors.fill: parent
        Component.onCompleted: setSource("ModelView.qml", { c: root.c, steady: root.steady, bare: root.bare })
    }
    Binding { target: view.item; when: root.in3d; property: "mesh"; value: root.mesh }
    Binding { target: view.item; when: root.in3d; property: "size"; value: root.size }
    Binding { target: view.item; when: root.in3d; property: "layout"; value: root.layout }
    Image {
        anchors.centerIn: parent
        width: Math.min(parent.width, parent.height) * 0.7; height: width
        visible: view.status === Loader.Error || view.item && view.item.failed
        source: visible && root.picture ? "file://" + root.picture : ""
        fillMode: Image.PreserveAspectFit; asynchronous: true
    }
    AppIconButton {
        anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 10
        visible: root.preview !== null && root.shows
        c: root.c
        glyph: "maximize"; tip: "Full screen: the model alone"; keys: "f"; tipAlign: "right"
        onClicked: root.enlarge()
    }
}
