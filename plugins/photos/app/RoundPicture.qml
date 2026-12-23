import QtQuick

// A picture filling its place, what doesn't fit cut from its sides, with round corners (round.frag). `picture` is the
// Image it draws, which stays hidden itself
ShaderEffect {
    id: root
    required property Image picture
    property real radius: 5
    readonly property var source: picture
    readonly property size area: Qt.size(width, height)
    // The picture's shape over the place's: over 1, its sides go; under it, its top and bottom
    readonly property real over: picture.implicitHeight > 0 && height > 0 && width > 0
                                 ? picture.implicitWidth / picture.implicitHeight / (width / height) : 1
    readonly property size part: Qt.size(Math.min(1, 1 / over), Math.min(1, over))
    fragmentShader: Qt.resolvedUrl("round.frag.qsb")
}
