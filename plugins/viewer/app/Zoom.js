.pragma library
// Viewer's zoom rules, apart from the window so zoom_test.py can run them: how big a page is drawn, what fits, the
// steps ⌘+ and ⌘− go through, and how many pixels a page is rendered at. A zoom is a share of the page's printed size:
// 1 is 100 %, a PDF point (1/72 in) drawn as 96/72 logical pixels, as every PDF viewer's 100 % is.

var PX_PER_PT = 96 / 72
var MIN = 0.1                      // 10 %: a long document's pages as a strip of thumbnails
var MAX = 4                        // 400 %: past it a page's picture grows too big to keep (MAX_PIXELS)
var MARGIN = 24                    // room at the page's sides when it fits the width
var GAP = 12                       // between two pages, and above the first and below the last
// The steps of ⌘+ and ⌘−, as Chromium's and Preview's: a zoom between two goes to the next one in that direction
var STEPS = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4]
// The most pixels one page is rendered at (32 MP, 128 MB as a texture): an A4 page at 400 % on a 1.2-scaled screen
// is ~20 MP. A larger page (A3 at 400 %, a poster) is rendered smaller and drawn scaled up, rather than taking the
// memory a few such pictures would.
var MAX_PIXELS = 32e6

function clamp(z) { return Math.max(MIN, Math.min(MAX, z)) }

// The zoom that makes the widest page fill the view's width, its margins aside
function fitWidth(viewW, pageW) {
    if (!(viewW > 0) || !(pageW > 0)) return 1
    return clamp((viewW - 2 * MARGIN) / (pageW * PX_PER_PT))
}

// The zoom that shows the largest page whole, its width and its height
function fitPage(viewW, viewH, pageW, pageH) {
    if (!(viewH > 0) || !(pageH > 0)) return fitWidth(viewW, pageW)
    return Math.min(fitWidth(viewW, pageW), clamp((viewH - 2 * GAP) / (pageH * PX_PER_PT)))
}

// ⌘+ from z: the next step above it (a hair's margin, so 1.0999 doesn't step to 1.1)
function stepIn(z) {
    for (var i = 0; i < STEPS.length; i++) if (STEPS[i] > z * 1.001) return STEPS[i]
    return MAX
}
// ⌘− from z: the next step below it
function stepOut(z) {
    for (var i = STEPS.length - 1; i >= 0; i--) if (STEPS[i] < z * 0.999) return STEPS[i]
    return MIN
}

// A page's drawn size in logical pixels at zoom z, whole pixels so its edges stay sharp
function pageSize(ptW, ptH, z) {
    return { w: Math.round(ptW * PX_PER_PT * z), h: Math.round(ptH * PX_PER_PT * z) }
}

// The pixels a page drawn w × h logical pixels is rendered at on a screen of dpr device pixels per logical one: as many
// as it shows, so it is sharp at any zoom, but never more than MAX_PIXELS
function renderSize(w, h, dpr) {
    var rw = w * dpr, rh = h * dpr
    if (rw * rh > MAX_PIXELS) {
        var k = Math.sqrt(MAX_PIXELS / (rw * rh))
        rw *= k; rh *= k
    }
    return { w: Math.max(1, Math.round(rw)), h: Math.max(1, Math.round(rh)) }
}

// Where the view goes after a zoom, so the point under `at` (the pointer, or the view's middle) stays under it: the
// point was `frac` of the way down its page (0 its top, 1 its bottom), and that page's top is now at newTop in the
// content. Returns the new contentY.
function keepY(frac, newTop, newH, at) {
    return newTop + frac * newH - at
}

// The same across: the content's width was oldW and is newW, the point `at` from the view's left edge
function keepX(contentX, oldW, newW, at, viewW) {
    if (newW <= viewW) return 0
    var x = (contentX + at) / Math.max(1, oldW) * newW - at
    return Math.max(0, Math.min(newW - viewW, x))
}

// The page Space (d 1) or ⇧Space (d -1) goes to: from the page at the view's top, the next one; back, the same page's
// top when it is scrolled into (more than a few pixels above the view), else the one before. top: how far the view's
// top is into that page, in pixels.
function pageStep(page, top, d, count) {
    if (count < 1) return 0
    if (d < 0 && top > 4) return page
    return Math.max(0, Math.min(count - 1, page + d))
}

// "3 / 12": the page at the view's top third, counted from 1
function label(page, count) { return count > 0 ? (page + 1) + " / " + count : "" }

// A page number typed (counted from 1) as an index, or -1 when it isn't one of the document's
function typedPage(text, count) {
    var t = String(text).trim()
    if (!/^[0-9]+$/.test(t)) return -1
    var n = parseInt(t, 10)
    return n >= 1 && n <= count ? n - 1 : -1
}

// "125 %"
function percent(z) { return Math.round(z * 100) + " %" }
