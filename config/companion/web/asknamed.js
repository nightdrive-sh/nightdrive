// The pictures Ask Claude's answers name (#6024). Its answers are put together on the page from the desktop's events
// (askdata.js), so they come without theirs, unlike a thread's lines: the desktop's own rule (shared/NamedPictures.js)
// says which paths an answer names, and the computer which of the conversation's are there (GET /api/named?of=ask:ID,
// lib/namedpics.py). None there, or no answer: the path stays words.
const Named = await import("./shared/NamedPictures.js").catch(() => null);

let of = "";                    // the conversation they are of
let there = new Map();          // path → { name, url }, as the computer last said
let asked = new Set();          // "answer's number|path" asked about
let wanted = new Set();         // and those to ask about
let asking = false;

// The pictures in text, the nth entry of conversation id; came() is called when more are known. Asked for each answer
// and not once a path: "I'll save it to /tmp/x.png" is said before it is there, and "Redone: /tmp/x.png" of a new one
export function namedIn(id, n, text, came) {
  if (!Named || !id) return [];
  if (id !== of) { of = id; there = new Map(); asked = new Set(); wanted = new Set(); }
  const paths = Named.find(text, "~").map(p => p.path);
  for (const p of paths) if (!asked.has(`${n}|${p}`)) wanted.add(`${n}|${p}`);
  if (wanted.size && !asking) {
    asking = true;
    queueMicrotask(() => ask(came));        // once for all the answers drawn now
  }
  return paths.map(p => there.get(p)).filter(Boolean);
}

async function ask(came) {
  const id = of, keys = [...wanted];
  let pictures = null;
  try {
    const r = await fetch(`/api/named?of=${encodeURIComponent("ask:" + id)}`);
    if (r.status < 500) pictures = (await r.json()).pictures || [];
  } catch { /* the computer went: asked again as the view is next drawn */ }
  asking = false;
  if (id === of && pictures) {
    there = new Map(pictures.map(p => [p.path, p]));
    for (const k of keys) { asked.add(k); wanted.delete(k); }
  }
  if (pictures || id !== of) came();
}
