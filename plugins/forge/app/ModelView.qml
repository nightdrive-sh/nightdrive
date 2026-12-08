import QtQuick
import QtQuick3D
import QtQuick3D.AssetUtils

// The bed as it will be printed, in 3D: the model (a .glb of nightforge's, lib/glb.py) on each copy's place, its brim's
// ground under it; of a plate of several, each of its models (layout.parts). A drag turns it, the wheel or two fingers zoom, a double click looks at it all again. It is drawn only
// when something moves. In a file of its own that ModelPage loads, so a machine without QtQuick3D shows a picture instead.
Item {
    id: root
    required property QtObject c
    property string mesh: ""                // the .glb's path
    property var layout: null               // Draft.layout
    property var size: [0, 0, 0]            // one copy's, mm
    readonly property var bed: layout ? layout.bed : [220, 220, 250]
    // What lies on it: { mesh, size, brim, places: [[x, y, turn]] }. A plate's size and place are the whole group's
    readonly property var parts: layout && layout.parts ? layout.parts
                               : [{ mesh: mesh, size: size, brim: layout ? layout.brim : 0, places: layout ? layout.places : [] }]
    property bool failed: false
    property bool steady: false             // another mesh is the same thing changed: the eye stays (TemplatePage)
    readonly property string meshes: parts.map(p => p.mesh || "").join("\n")

    // Near enough to see the copies, far enough to see they are on a bed: half of what is in sight, mm
    readonly property real reach: {
        let r = 0
        for (const p of layout ? layout.places : [])
            r = Math.max(r, Math.abs(p[0] - bed[0] / 2) + size[0] / 2, Math.abs(p[1] - bed[1] / 2) + size[1] / 2)
        return Math.max(45, Math.min(bed[0] / 2, r * 1.15), size[2] * 0.7)
    }
    property real zoom: 1                   // the wheel's
    property real yaw: -32
    property real pitch: 52
    function reset() { zoom = 1; yaw = -32; pitch = 52 }
    // Another print is looked at from the start; more copies of this one only move the camera back
    onMeshesChanged: { failed = false; if (!steady) reset() }

    Component { id: entry; InstanceListEntry {} }
    function fill(table, places, z, scale) {
        const old = Array.from(table.instances), list = []      // a copy: the property itself would be the new list below
        for (const p of places)
            list.push(entry.createObject(table, { position: Qt.vector3d(p[0] - bed[0] / 2, p[1] - bed[1] / 2, z), scale: scale,
                                                  eulerRotation: Qt.vector3d(0, 0, p[2] || 0) }))
        table.instances = list
        for (const o of old) o.destroy()
    }

    View3D {
        anchors.fill: parent
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }
        Node {
            eulerRotation.z: root.yaw
            Node {
                z: Math.min(root.size[2] / 2, root.reach / 2)
                eulerRotation.x: root.pitch
                PerspectiveCamera {
                    fieldOfView: 30
                    // Horizontal in a tall pane, so the bed's sides stay in sight there too
                    fieldOfViewOrientation: root.width < root.height ? PerspectiveCamera.Horizontal : PerspectiveCamera.Vertical
                    z: root.reach * 6.4 / root.zoom
                    clipNear: 5
                    clipFar: 8000
                    Behavior on z { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                }
            }
            // The light turns with the eye, so every side is lit when it is looked at
            DirectionalLight { eulerRotation.x: 35; eulerRotation.y: -35; brightness: 1.1 }
            DirectionalLight { eulerRotation.x: 75; eulerRotation.y: 40; brightness: 0.45 }
        }

        // The bed: a plate and its lines, 20 mm apart from the middle
        component Flat: PrincipledMaterial { lighting: PrincipledMaterial.NoLighting; cullMode: Material.NoCulling }
        Model {
            source: "#Rectangle"
            scale: Qt.vector3d(root.bed[0] / 100, root.bed[1] / 100, 1)
            z: -0.3
            materials: Flat { baseColor: root.c.raised }
        }
        Repeater3D {
            model: 2 * (2 * Math.floor(root.bed[0] / 40) + 1) + 4
            Model {
                required property int index
                readonly property int lines: 2 * Math.floor(root.bed[0] / 40) + 1
                readonly property bool edge: index >= 2 * lines
                readonly property bool along: index % 2 === 0
                readonly property real at: edge ? (index - 2 * lines < 2 ? -1 : 1) * root.bed[along ? 0 : 1] / 2
                                                : (Math.floor(index / 2) - (lines - 1) / 2) * 20
                readonly property real thick: edge ? 0.9 : 0.4
                source: "#Rectangle"
                position: along ? Qt.vector3d(at, 0, -0.1) : Qt.vector3d(0, at, -0.1)
                scale: along ? Qt.vector3d(thick / 100, root.bed[1] / 100, 1) : Qt.vector3d(root.bed[0] / 100, thick / 100, 1)
                materials: Flat { baseColor: root.c.line }
            }
        }
        // By their number, so more copies of one don't load it again
        Repeater3D {
            model: root.parts.length
            Node {
                id: one
                required property int index
                readonly property var part: root.parts[index] || { mesh: "", size: [0, 0, 0], brim: 0, places: [] }
                function place() {
                    const b = 2 * Math.max(part.brim, 1.5)
                    root.fill(copies, part.places, 0, Qt.vector3d(1, 1, 1))
                    root.fill(grounds, part.places, 0.15, Qt.vector3d((part.size[0] + b) / 100, (part.size[1] + b) / 100, 0.001))
                }
                onPartChanged: place()
                Component.onCompleted: place()
                Model {
                    source: "#Cube"
                    instancing: InstanceList { id: grounds }
                    materials: Flat { baseColor: Qt.tint(root.c.solid, Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.28)) }
                }
                RuntimeLoader {
                    source: one.part.mesh ? "file://" + one.part.mesh.split("/").map(encodeURIComponent).join("/") : ""
                    instancing: InstanceList { id: copies }
                    onStatusChanged: if (status === RuntimeLoader.Error) root.failed = true
                }
            }
        }
    }

    DragHandler {
        target: null
        property real yaw0
        property real pitch0
        onActiveChanged: if (active) { yaw0 = root.yaw; pitch0 = root.pitch }
        onActiveTranslationChanged: if (active) {
            root.yaw = yaw0 - activeTranslation.x * 0.4
            root.pitch = Math.max(0, Math.min(88, pitch0 - activeTranslation.y * 0.4))      // never from under the bed
        }
        cursorShape: active ? Qt.ClosedHandCursor : undefined
    }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => root.zoom = Math.max(0.35, Math.min(6, root.zoom * Math.pow(1.0015, e.angleDelta.y)))
    }
    PinchHandler { target: null; onScaleChanged: d => root.zoom = Math.max(0.35, Math.min(6, root.zoom * d)) }
    TapHandler { onDoubleTapped: root.reset() }
}
