"""Where a page's sections stand (#5129): rows on top of each other, each with columns of its own, each column one or
more sections stacked.

The sections stay one flat list, each with its place as plain numbers, so an older Home still shows them all, under
each other, and keeps the numbers when it syncs:

    row      the row it is in, counted from 1; rows stand in the order of their numbers
    column   its column there, from the left; those with the same one are stacked, in the list's order
    share    how wide its column is beside the row's others (2 beside 1: twice as wide); the column's first that has one
             says it, and none is 1

Only the order of the numbers means something, so a gap left by an emptied column or row closes by itself. A section
without a row is a row of its own after the one before it in the list: a page that says nothing is one column. What is
out of range shows at the nearest that fits, and stays in the file as it is until its row (or a page in one column) is
arranged anew by hand. A row that has just one column is the same
as a row for each of its sections, and is taken as those.

app/Rows.js reads the same numbers for the window, and lays the sections out; rows_test.py holds the two together.
"""
MAX_COLUMNS, MAX_SHARE = 6, 4
MIN_WIDTH = 270           # px: a column under this, and its row shows fewer columns. Two fit in the window as it opens (860)
KEYS = ("row", "column", "share")
SIDES = ("over", "under", "left", "right", "above", "below")


def whole(v):
    """v as a whole number, or None. JSON has no line between 2 and 2.0, and neither has the window"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or isinstance(v, float) and not v.is_integer():
        return None
    return int(v)


def given_share(column):
    """The share the column says, as it is in the file; None: none"""
    return next((n for n in (whole(s.get("share")) for s in column) if n is not None), None)


def share_of(column):
    given = given_share(column)
    return max(1, min(MAX_SHARE, 1 if given is None else given))


def leave(column, s):
    """Before s goes from its column: the share it alone may have said stays with the next"""
    mates = [x for x in column if x is not s]
    if mates and given_share(mates) is None and given_share(column) is not None:
        mates[0]["share"] = given_share(column)


def without(sections, s):
    """The list with s gone. The others keep their numbers, whose gap closes by itself"""
    for row in shape(sections):
        for column in row:
            if s in column:
                leave(column, s)
    return [x for x in sections if x is not s]


def shape(sections):
    """The page as [row], a row [column], a column [section, …]: no empty ones"""
    rows, last, loose = {}, float("-inf"), 0
    for s in sections:
        n = whole(s.get("row"))
        if n is None:
            loose += 1
            rows[last, loose] = [s]
        else:
            last = n
            rows.setdefault((n, 0), []).append(s)
    out = []
    for _, row in sorted(rows.items(), key=lambda r: r[0]):
        columns = {}
        for s in row:
            n = whole(s.get("column"))
            columns.setdefault(1 if n is None else n, []).append(s)
        ordered = [columns[n] for n in sorted(columns)]
        ordered[MAX_COLUMNS - 1:] = [[s for c in ordered[MAX_COLUMNS - 1:] for s in c]] if len(ordered) > MAX_COLUMNS else ordered[MAX_COLUMNS - 1:]
        out += [[[s]] for s in ordered[0]] if len(ordered) == 1 else [ordered]
    return out


def flat(rows):
    """The sections in reading order: a row's columns from the left, each from the top"""
    return [s for row in rows for column in row for s in column]


def ids(row):
    return [[s["id"] for s in column] for column in row]


def written(rows, before):
    """The list that has the sections as rows says. before: shape() before the change; a row that is as it was keeps its
    columns' numbers, what is out of range here among them. A page in one column has no numbers at all, as before it had
    any"""
    rows = [[c for c in row if c] for row in rows]
    rows = [r for row in rows if row for r in ([[[s]] for s in row[0]] if len(row) == 1 else [row])]
    was = [ids(row) for row in before]
    plain = all(len(row) == 1 for row in rows)
    for i, row in enumerate(rows):
        same = ids(row) in was
        for j, column in enumerate(row):
            share = given_share(column) if len(row) > 1 else None
            for s in column:
                if plain:
                    for k in KEYS:
                        s.pop(k, None)
                    continue
                s["row"] = i + 1
                if same:
                    continue
                s["column"] = j + 1
                s.pop("share", None)
                if share not in (None, 1):
                    s["share"] = share
    return flat(rows)


def find(rows, sid):
    return next((i, j, k) for i, row in enumerate(rows) for j, column in enumerate(row) for k, s in enumerate(column) if s["id"] == sid)


def put(sections, sid, side, target):
    """The list with sid over or under the section target in its column, in a new column at its column's left or right,
    or in a new row above or below its row. target may be sid itself: out of its column, or of its row. None: the row has
    all the columns it can"""
    before = shape(sections)
    rows = [[list(c) for c in row] for row in before]
    i, j, k = find(rows, sid)
    s, alone = rows[i][j][k], len(rows[i][j]) == 1
    ti, tj, tk = find(rows, target)
    leave(rows[i][j], s)
    rows[i][j][k] = None               # its old place is kept empty until the new one is made, so target's doesn't move
    share = given_share([s]) if alone and ti == i else None
    if side in ("over", "under"):
        mates = [x for x in rows[ti][tj] if x]
        rows[ti][tj].insert(tk + (side == "under"), s)
        share = given_share(mates) if mates else share
    elif side in ("left", "right"):
        rows[ti].insert(tj + (side == "right"), [s])
    else:
        rows.insert(ti + (side == "below"), [[s]])
    rows = [[[x for x in c if x] for c in row] for row in rows]
    rows = [[c for c in row if c] for row in rows]
    if any(len(row) > MAX_COLUMNS for row in rows):
        return None
    row = next(r for r in rows if any(s in c for c in r))
    if ids(row) not in [ids(r) for r in before]:
        # The column's share is said by its first that has one: the newcomer's, which has the column's own now
        s.pop("share", None)
        if share is not None:
            s["share"] = share
    return written(rows, before)


def widen(sections, sid, share):
    """The list with sid's column that many shares wide"""
    i, j, _ = find(shape(sections), sid)
    for s in shape(sections)[i][j]:
        s.pop("share", None)
        if share > 1:
            s["share"] = share
    return sections


# As the window lays them out

def lines(row, width, gap):
    """The lines a row takes when it has `width` px: [[(column, px), …], …]. One, while every column has MIN_WIDTH; else as
    few as give each its own, about as many columns on each, in their order"""
    for n in range(1, len(row) + 1):
        out, at = [], 0
        for i in range(n):
            size = len(row) // n + (i < len(row) % n)
            line = row[at:at + size]
            at += size
            one = (width + gap) / sum(share_of(c) for c in line)
            out.append([(c, share_of(c) * one - gap) for c in line])
        if n == len(row) or all(px >= MIN_WIDTH for line in out for _, px in line):
            return out
