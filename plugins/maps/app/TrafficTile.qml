import QtQuick
import qs
import qs.kit
import "TrafficInfo.js" as Info

// A disturbance of the traffic opened on the map (#6064, StopTile): what it is, where, since when and until when, how much it hampers, and
// whose word it is. Its own words are as its source wrote them, in the country's language.
StopTile {
    id: root
    required property QtObject traffic  // Traffic
    readonly property var none: ({ id: "", source: "", kind: "", title: "", details: "", start: 0, end: 0, severity: "", link: "", lat: 0, lng: 0 })
    readonly property var i: stop || none
    property var kind: ({ label: "", glyph: "info", tone: "quiet" })       // as it was while the tile goes away, too
    property var source: null
    now: traffic.item ? Object.assign({ lng: traffic.item.at[0], lat: traffic.item.at[1] }, traffic.item) : null
    onStopChanged: if (stop && traffic.item) { kind = traffic.kindOf(stop); source = traffic.sourceOf(stop) }
    hidden: traffic.hands.charge.hidden
    onClosed: traffic.close()

    sign: Rectangle {
        width: words.width + 18; height: 24; radius: 7
        color: root.traffic.tint(root.i, root.c)
        Row {
            id: words
            anchors.centerIn: parent
            spacing: 6
            Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: Icons.g(root.kind.glyph); font.family: Icons.familyMedium; font.pixelSize: 13; color: root.c.solid }
            Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: root.kind.label; color: root.c.solid; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.bold }
        }
    }
    StopTile.Name { c: root.c; text: root.i.title; maximumLineCount: 4 }
    StopTile.Words { c: root.c; text: Info.whole(root.i, root.traffic.now, root.traffic.form); color: root.c.text }
    StopTile.Words { c: root.c; visible: text !== ""; text: Info.severity(root.i); color: root.i.severity === "high" ? root.c.danger : root.c.warning }
    StopTile.Words { c: root.c; visible: text !== ""; topPadding: 4; text: root.i.details; color: root.c.text; lineHeight: 1.1 }
    StopTile.Words {
        c: root.c
        visible: !!root.source
        topPadding: 6
        font.pixelSize: Theme.size.caption
        textFormat: Text.StyledText
        linkColor: root.c.dim
        text: !root.source ? "" : "Source: " + root.a(root.source.credit.url, root.source.credit.text) + ", " + root.a(root.source.credit.licence_url, root.source.credit.licence)
            + (root.i.link ? " · " + root.a(root.i.link, "More") : "")
        onLinkActivated: link => Qt.openUrlExternally(link)
        HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
    }
    // Its words may hold a < or a quote
    function a(url, text) { const esc = t => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); return '<a href="' + esc(url) + '">' + esc(text) + "</a>" }
}
