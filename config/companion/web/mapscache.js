// What the Maps view has fetched, kept on the device (#6020; IndexedDB): the map's tiles looked at, so a place seen before opens at
// once and without a connection, and the services' answers, as their usage policies ask. What was looked at and searched
// for is the user's own: it stays here, and the least lately used goes when there is too much.
// Without IndexedDB (a private window) nothing is kept, and everything is fetched each time.
const NAME = "nightdrive-maps";
// The bytes each may take. charging: the country's points and their states, one of each (mapsafirnet.js), so never pruned
const STORES = { tiles: 80 * 1024 * 1024, answers: 4 * 1024 * 1024, charging: 0 };
const PRUNE_EVERY = 60;               // puts between looks at the size
const TOUCH_MS = 24 * 3600 * 1000;    // a use is written down once a day, not at each read
const puts = { tiles: 0, answers: 0 };       // not charging
let db = null;

const done = r => new Promise((yes, no) => { r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); });
function open() {
  return db ??= new Promise(yes => {
    let r;
    try { r = indexedDB.open(NAME, 2); } catch { return yes(null); }
    r.onupgradeneeded = () => {
      for (const s of Object.keys(STORES)) if (!r.result.objectStoreNames.contains(s)) r.result.createObjectStore(s, { keyPath: "key" }).createIndex("used", ["used", "size"]);
    };
    r.onsuccess = () => {
      r.result.onclose = () => { db = null; };
      r.result.onversionchange = () => { r.result.close(); db = null; };        // a page of a later version waits for this
      yes(r.result);
    };
    r.onerror = r.onblocked = () => yes(null);
  });
}

// → { key, data, at (when it was fetched), used, size, … } or null
export async function kept(store, key) {
  try {
    const d = await open();
    if (!d) return null;
    const row = await done(d.transaction(store).objectStore(store).get(key));
    if (row && Date.now() - row.used > TOUCH_MS) {
      row.used = Date.now();
      d.transaction(store, "readwrite").objectStore(store).put(row);
    }
    return row || null;
  } catch { return null; }
}

// more: what else to keep of it (a tile's version)
export async function keep(store, key, data, more = {}) {
  try {
    const d = await open();
    if (!d) return;
    const size = !(store in puts) ? 0 : data.byteLength ?? JSON.stringify(data).length * 2;
    await done(d.transaction(store, "readwrite").objectStore(store).put({ ...more, key, data, size, at: Date.now(), used: Date.now() }));
    if (store in puts && ++puts[store] % PRUNE_EVERY === 1) await prune(d, store);
  } catch { /* full, or gone: the answer is shown all the same */ }
}

// Over its room: the least lately used go, down to four fifths. The index has the sizes, so no tile is read for it
async function prune(d, store) {
  const all = [];
  const walk = d.transaction(store).objectStore(store).index("used").openKeyCursor();
  await new Promise((yes, no) => {
    walk.onerror = no;
    walk.onsuccess = () => {
      const c = walk.result;
      if (!c) return yes();
      all.push([c.primaryKey, c.key[1]]);
      c.continue();
    };
  });
  let size = all.reduce((n, [, s]) => n + s, 0);
  if (size <= STORES[store]) return;
  const out = d.transaction(store, "readwrite").objectStore(store);
  for (const [key, s] of all) {
    if (size <= STORES[store] * 0.8) break;
    out.delete(key);
    size -= s;
  }
}
