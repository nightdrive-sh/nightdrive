"""Whether an edit that came is the one here already, in other bytes. The tool that brought the earlier photos got some edits from iCloud
as a JPEG, though named .heic, and iCloud has them as HEIC: neither the size nor anything else in iCloud's list tells those from an edit
made since, so the pictures themselves are compared (#6279)"""
import library
import thumbs

SIDE = 2048     # px both are drawn at
CELLS = 256     # and then this many squares each way, whose mean colours are compared
# How much of 255 a square may differ, and a colour over the whole picture. Of 60 such pairs of 12 MP the most were 5 and 0.06; a spot of
# 20 px made 10 darker, as a faint blemish taken away is, gives 8, and the whole picture made one step brighter 1
MOST, OVERALL = 6, 0.3


def _cells(path):
    P = thumbs._pixbuf()
    pb, *size = thumbs.load(str(path), 0, 0, 1, (SIDE, SIDE))
    pb = pb.scale_simple(CELLS, CELLS, P.InterpType.BILINEAR)
    data, row, n = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
    return size, [data[y * row + x * n + k] for y in range(CELLS) for x in range(CELLS) for k in range(3)]


def picture(a, b):
    """Whether two files have the same picture. False when either can't be drawn: one too many is better than an edit that never came"""
    try:
        broken = thumbs.glib_error()
    except ImportError:
        return False
    try:
        (size, one), (other, two) = _cells(a), _cells(b)
    except (library.LibraryError, OSError, ValueError, TypeError, broken):
        return False
    apart = [i - j for i, j in zip(one, two)]
    return size == other and max(map(abs, apart)) <= MOST and all(abs(sum(apart[k::3])) <= OVERALL * CELLS ** 2 for k in range(3))
