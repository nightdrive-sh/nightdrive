import QtQuick

// An article's picture at the left of its first page in a wide window (Pages.qml's beside, #5663), the column's width
// (its Loader's). A portrait one is whole, as tall as the page lets it be; a landscape one is cut at its sides to 4:5,
// as whole it would be a stamp beside the two columns of text.
Image {
    id: pic
    required property var image             // the story's: { path, w, h }
    required property real pageH
    readonly property real shape: image && image.w ? image.h / image.w : 1

    height: Math.round(Math.min(pageH, width * Math.max(shape, 1.25)))
    source: image && image.path ? "file://" + image.path : ""
    // Wide enough that its height, too, is sharp once the sides are cut
    sourceSize.width: Math.min(2400, Math.round(1.5 * Math.max(width, height / shape)))
    fillMode: Image.PreserveAspectCrop
    asynchronous: true
}
