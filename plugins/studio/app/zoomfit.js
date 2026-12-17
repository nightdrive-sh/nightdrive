.pragma library
// The zoom buttons' middle one and the 0 key (#5380): a comfortable width, a few whole bars filling the view, from the
// bar the playhead is in while it is in sight, else the bar at the view's left edge, so it works mid-song too.
// Pure, for PianoRoll and AudioLane alike (and node in zoomfit_test.py).
//
// view: the view's width in px; fitPpb: px a beat at zoom 1 (the whole song); ppb, viewX: the zoom and scroll now;
// beats, bpb: the song's length and a bar's beats; playBeat: the playhead (the marker when stopped).
// Returns { zoom, x }: the zoom clamped to [minZoom, maxZoom] and the view's new left edge in content px, within the grid
// (contentWidth is the song's beats at the new ppb + pad).
function fit(view, fitPpb, ppb, viewX, beats, bpb, playBeat, minZoom, maxZoom, bars, pad) {
    const span = Math.max(1, bars * bpb)
    const zoom = Math.max(minZoom, Math.min(maxZoom, view / span / fitPpb))
    const px = playBeat * ppb - viewX
    const from = px >= 0 && px <= view ? playBeat : viewX / ppb
    const bar = Math.max(0, Math.floor(from / bpb + 1e-9))
    const nextPpb = fitPpb * zoom
    const width = Math.max(view, beats * nextPpb + pad)
    const x = Math.max(0, Math.min(width - view, bar * bpb * nextPpb))
    return { zoom: zoom, x: x }
}
