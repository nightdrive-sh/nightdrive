import QtQuick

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
    readonly property bool in3d: view.status === Loader.Ready
    function reset() { if (view.item) view.item.reset() }
    clip: true
    Loader {
        id: view
        anchors.fill: parent
        Component.onCompleted: setSource("ModelView.qml", { c: root.c, steady: root.steady })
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
}
