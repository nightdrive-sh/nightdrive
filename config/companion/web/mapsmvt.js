// The points of a layer of a vector tile (Mapbox Vector Tile 2.1), as plugins/maps/lib/mvt.py reads them (#6021): the map has its own
// reader, which it doesn't give out. Pure, so it runs in node; what isn't a tile throws.
const LAYERS = 3, NAME = 1, FEATURES = 2, KEYS = 3, VALUES = 4, EXTENT = 5;       // a layer's
const ID = 1, TAGS = 2, KIND = 3, SHAPE = 4;                                       // a feature's
const POINT = 1, TEXT = 1;
const text = new TextDecoder();

// Not with <<, which is good for 32 bits only: OpenStreetMap's ids take more
function number(b, i) {
  let out = 0, by = 1;
  for (;;) {
    if (i >= b.length) throw new Error("cut short");
    const v = b[i++];
    out += (v & 127) * by;
    by *= 128;
    if (v < 128) return [out, i];
  }
}
function* fields(b) {
  for (let i = 0; i < b.length;) {
    let key, value;
    [key, i] = number(b, i);
    const wire = key & 7;
    if (wire === 0) [value, i] = number(b, i);
    else {
      let long = { 1: 8, 5: 4 }[wire];
      if (wire === 2) [long, i] = number(b, i);
      if (long === undefined || i + long > b.length) throw new Error("no vector tile");
      value = b.subarray(i, i += long);
    }
    yield [Math.floor(key / 8), value];
  }
}
function numbers(b) {
  const out = [];
  for (let i = 0, n; i < b.length;) { [n, i] = number(b, i); out.push(n); }
  return out;
}
const signed = n => n % 2 ? -(n + 1) / 2 : n / 2;
// A name's text; a value of any other kind isn't one we ask for
function value(b) {
  for (const [kind, v] of fields(b)) return kind === TEXT ? text.decode(v) : null;
  return null;
}

// [{ id, tags, lat, lng }] of the points in a layer of the tile z/x/y; those in its margin are the next tile's
export function points(data, layer, z, x, y) {
  const out = [];
  for (const [n, body] of fields(new Uint8Array(data))) {
    if (n !== LAYERS) continue;
    const parts = [...fields(body)];
    if (!parts.some(([k, v]) => k === NAME && text.decode(v) === layer)) continue;
    const of = k => parts.filter(p => p[0] === k).map(p => p[1]);
    const keys = of(KEYS).map(v => text.decode(v)), values = of(VALUES).map(value), extent = of(EXTENT)[0] ?? 4096;
    for (const f of of(FEATURES)) {
      const got = Object.fromEntries(fields(f));
      if (got[KIND] !== POINT) continue;
      const tags = got[TAGS] ? numbers(got[TAGS]) : [], shape = numbers(got[SHAPE]);
      const across = signed(shape[1]) / extent, down = signed(shape[2]) / extent;        // after the first command
      if (!(across >= 0 && across < 1 && down >= 0 && down < 1)) continue;
      const named = {};
      for (let i = 0; i + 1 < tags.length; i += 2) named[keys[tags[i]]] = values[tags[i + 1]];
      out.push({ id: got[ID] || 0, tags: named, lat: Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + down) / 2 ** z))) * 180 / Math.PI, lng: (x + across) / 2 ** z * 360 - 180 });
    }
  }
  return out;
}
