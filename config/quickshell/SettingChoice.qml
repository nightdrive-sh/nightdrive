import QtQuick
import qs.kit as Kit

// One of a few choices side by side (the kit's AppSegments): title, an optional explanation, `options` (the labels) and
// `current` (an index); picked(i). (plugins/README.md › Settings windows)
Column {
    id: ch
    property string title: ""
    property string desc: ""
    property var options: []
    property int current: 0
    signal picked(int v)
    topPadding: 8; bottomPadding: 8
    spacing: 10
    Column {
        width: parent.width
        spacing: 4
        Text { width: parent.width; text: ch.title; color: Theme.text; font { family: Theme.font; pixelSize: Theme.size.text } }
        Text {
            visible: ch.desc !== ""
            width: parent.width
            text: ch.desc
            wrapMode: Text.Wrap
            lineHeight: 1.15
            color: Theme.dim
            font { family: Theme.font; pixelSize: Theme.size.small }
        }
    }
    // The kit's segmented switch (#4976), as the apps have it: its fill slides to the part picked. As wide as its
    // labels, at the left under the title, rather than stretched over the column
    Kit.AppSegments {
        c: look
        large: true
        options: ch.options.map(o => ({ label: o }))
        current: ch.current
        onPicked: i => ch.picked(i)
    }
    Kit.AppLook { id: look }
}
