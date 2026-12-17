.pragma library

// ← → with nothing selected (#5354): the playhead to the next or previous step of size (a grid step, or with ⇧ a bar).
// From between two steps (while playing) it goes to the nearer one in that direction, as a DAW's does; never before the
// song's start, nor past the last step inside it, so Play from there still has something to play.
function step(beat, dir, size, end) {
    if (!(size > 0)) return beat
    const eps = 1e-6
    const n = dir > 0 ? Math.floor(beat / size + eps) + 1 : Math.ceil(beat / size - eps) - 1
    const last = Math.max(0, Math.floor((end - eps) / size) * size)
    return Math.max(0, Math.min(last, n * size))
}
