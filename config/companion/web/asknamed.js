// The pictures Ask Claude's answers name (#6024). Its answers are put together on the page from the desktop's events
// (askdata.js), so they come without theirs, unlike a thread's lines: the desktop's own rule (shared/NamedPictures.js)
// says which paths an answer names, and the computer which of the conversation's are there (GET /api/named?of=ask:ID,
// lib/namedpics.py). It is asked once for each path; none there, or no answer: the path stays words.
const Named = await import("./shared/NamedPictures.js").catch(() => null);

let of = "";                    // the conversation they are of
let there = new Map();          // path → { name, url }
let asked = new Set();          // paths asked about
let asking = false;

// The pictures in text, an answer of conversation id; came() is called when more are known
export function namedIn(id, text, came) {
  if (!Named || !id) return [];
  if (id !== of) { of = id; there = new Map(); asked = new Set(); }
  const paths = Named.find(text, "~").map(p => p.path);
  if (!asking && paths.some(p => !asked.has(p))) ask(id, paths, came);
  return paths.map(p => there.get(p)).filter(Boolean);
}

async function ask(id, paths, came) {
  asking = true;
  let pictures = null;
  try {
    const r = await fetch(`/api/named?of=${encodeURIComponent("ask:" + id)}`);
    if (r.status < 500) pictures = (await r.json()).pictures || [];
  } catch { /* the computer went: asked again as the view is next drawn */ }
  asking = false;
  if (!pictures) return;
  if (id === of) {
    for (const p of pictures) there.set(p.path, p);
    for (const p of [...paths, ...there.keys()]) asked.add(p);      // one that isn't there isn't asked for again
  }
  came();
}
