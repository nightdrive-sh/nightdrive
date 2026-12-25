// A saved place's key, as the desktop makes it (plugins/maps/lib/favstore.py key_of, #6020): the first 16 hex digits of the SHA-256
// of its id in OpenStreetMap, or of its point to a metre. The page has to know it before the computer has answered, so that a
// place saved with the computer off can be renamed and removed too. Done here as crypto.subtle is only in a secure context,
// which the app's own nightdrive:// address may not be.
const primes = [];
for (let n = 2; primes.length < 64; n++) if (primes.every(p => n % p)) primes.push(n);
const part = x => ((x - Math.floor(x)) * 2 ** 32) | 0;
const K = primes.map(p => part(Math.cbrt(p))), H = primes.slice(0, 8).map(p => part(Math.sqrt(p)));
const turn = (x, n) => x >>> n | x << 32 - n;

export function sha256(text) {
  const bytes = new TextEncoder().encode(text), n = bytes.length;
  const all = new Uint8Array((n + 9 + 63 >> 6) << 6), view = new DataView(all.buffer);
  all.set(bytes);
  all[n] = 0x80;
  view.setUint32(all.length - 4, n * 8);
  const h = [...H], w = new Int32Array(64);
  for (let at = 0; at < all.length; at += 64) {
    for (let i = 0; i < 64; i++) {
      if (i < 16) { w[i] = view.getInt32(at + i * 4); continue; }
      const a = w[i - 15], b = w[i - 2];
      w[i] = w[i - 16] + (turn(a, 7) ^ turn(a, 18) ^ a >>> 3) + w[i - 7] + (turn(b, 17) ^ turn(b, 19) ^ b >>> 10);
    }
    let [a, b, c, d, e, f, g, k] = h;
    for (let i = 0; i < 64; i++) {
      const x = k + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + (e & f ^ ~e & g) + K[i] + w[i] | 0;
      const y = (turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
      [k, g, f, e, d, c, b, a] = [g, f, e, d + x | 0, c, b, a, x + y | 0];
    }
    [a, b, c, d, e, f, g, k].forEach((v, i) => { h[i] = h[i] + v | 0; });
  }
  return h.map(v => (v >>> 0).toString(16).padStart(8, "0")).join("");
}

const five = v => (v + 0).toFixed(5).replace(/^-(0\.0+)$/, "$1");       // no -0.00000
export const keyOf = p => sha256(p.id || `${five(p.lat)},${five(p.lng)}`).slice(0, 16);
