"""Whether an edit that came is the one here already, in other bytes. The tool that brought the earlier photos got some edits from iCloud
as a JPEG, though named .heic, and iCloud has them as HEIC: neither the size nor anything else in iCloud's list tells those from an edit
made since, so the pictures themselves are compared (#6279)"""
import library
import thumbs

SIDE = 512      # px both are drawn at
CELLS = 64      # and then this many squares each way, whose mean colours are compared
MOST = 4        # of 255, that a square may differ. Of 60 such pairs the most was 2; a spot of 60 px retouched in 12 MP made 7 or more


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
    return size == other and all(abs(i - j) <= MOST for i, j in zip(one, two))
