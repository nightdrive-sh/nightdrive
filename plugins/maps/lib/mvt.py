"""The points of a layer of a vector tile (Mapbox Vector Tile 2.1, github.com/mapbox/vector-tile-spec), read without a package
for it: a protobuf whose handful of fields are named here. What isn't one raises ValueError."""
import math

LAYERS = 3
NAME, FEATURES, KEYS, VALUES, EXTENT = 1, 2, 3, 4, 5        # a layer's
ID, TAGS, KIND, SHAPE = 1, 2, 3, 4                          # a feature's
POINT, TEXT, SIGNED = 1, 1, 6                               # KIND's, and a value's


def _number(b, i):
    out = shift = 0
    while True:
        out |= (b[i] & 127) << shift
        shift += 7
        i += 1
        if b[i - 1] < 128:
            return out, i


def _fields(b):
    i = 0
    while i < len(b):
        key, i = _number(b, i)
        wire = key & 7
        if wire == 0:
            value, i = _number(b, i)
        elif wire in (1, 2, 5):
            long, i = _number(b, i) if wire == 2 else (8 if wire == 1 else 4, i)
            value, i = b[i:i + long], i + long
            if i > len(b):
                raise ValueError("cut short")
        else:
            raise ValueError("no vector tile")
        yield key >> 3, value


def _numbers(b):
    out, i = [], 0
    while i < len(b):
        n, i = _number(b, i)
        out.append(n)
    return out


def _signed(n):
    return (n >> 1) ^ -(n & 1)


def _value(b):
    kind, value = next(_fields(b), (0, None))
    return value.decode() if kind == TEXT else _signed(value) if kind == SIGNED else value


def points(b, layer, z, x, y):
    """[(id, tags, lat, lng)] of the points in a layer of the tile z/x/y; those in its margin are the next tile's"""
    try:
        return list(_points(b, layer.encode(), z, x, y))
    except (IndexError, KeyError, UnicodeDecodeError, AttributeError, TypeError) as e:
        raise ValueError("no vector tile") from e


def _points(b, layer, z, x, y):
    for number, body in _fields(b):
        parts = list(_fields(body)) if number == LAYERS else []
        if (NAME, layer) not in parts:
            continue
        keys = [v.decode() for n, v in parts if n == KEYS]
        values = [_value(v) for n, v in parts if n == VALUES]
        extent = next((v for n, v in parts if n == EXTENT), 4096)
        for f in (dict(_fields(v)) for n, v in parts if n == FEATURES):
            if f.get(KIND) != POINT:
                continue
            tags, shape = _numbers(f.get(TAGS, b"")), _numbers(f[SHAPE])
            across, down = _signed(shape[1]) / extent, _signed(shape[2]) / extent       # after the first command
            if not (0 <= across < 1 and 0 <= down < 1):
                continue
            yield (f.get(ID, 0), {keys[k]: values[v] for k, v in zip(tags[::2], tags[1::2])},
                   math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + down) / 2 ** z)))), (x + across) / 2 ** z * 360 - 180)
