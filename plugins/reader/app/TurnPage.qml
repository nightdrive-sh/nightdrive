import QtQuick

// A page of a ListView turned a page at a time (Front's pages of stories, Pages' text), whose contents are made only
// once the turn has come to rest, or at once when the page comes into sight (#5535).
// The list keeps a page either side made (cacheBuffer), so a turn shows a page made already, but the turn itself brings
// the one after it into the buffer: made in the middle of the motion (a front page's cards, their headlines fitted
// with Text.Fit and their pictures put on the GPU; an article page's paragraphs set) it cost 17–46 ms in one frame, a
// frame or two missed at 60 Hz in a big window. Made when the list rests, the same work goes where no one sees it, and
// a little at a time (asynchronous), so a turn right after it still runs smooth. Measured: dev/turnframes.py.
Loader {
    id: page
    required property ListView listView
    required property int index
    // Where the page is in the list, by its index (the pages are as wide as the list, with its spacing between): its
    // own x is 0 when it is made, and set only when the list lays it out, so a page made in the motion looked in sight.
    // From the list's origin, which a new width moves when it is on a page past the first
    readonly property real at: listView.originX + index * (listView.width + listView.spacing)
    // Seen in the list's viewport now: then it is made at once, whatever the list is doing, or a quick second turn
    // would show an empty page
    readonly property bool inSight: at < listView.contentX + listView.width && at + listView.width > listView.contentX
    // The list at rest on its current page: no drag, no flick, no turn on its way
    readonly property bool settled: !listView.moving && listView.currentItem !== null && Math.abs(listView.contentX - listView.currentItem.x) < 1
    property bool made: false
    onInSightChanged: if (inSight) made = true
    onSettledChanged: if (settled) made = true
    Component.onCompleted: if (inSight || settled) made = true
    active: made
    // Out of sight it comes over several frames; in sight it must be there in this one
    asynchronous: !inSight
}
