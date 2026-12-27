import QtQuick
import qs

// A line of words about a copy (OpRow, OpLine, OpCard): cut short rather than wider, its digits all of one width, so a number that
// counts moves nothing beside it
Text {
    required property QtObject c
    textFormat: Text.PlainText
    elide: Text.ElideRight
    color: c.dim; font.family: c.font; font.pixelSize: Theme.size.caption
    font.features: { "tnum": 1 }
}
