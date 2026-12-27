// A conversation's lines changed one by one (#6136): what a view draws is compared with what is there, and only the
// lines that differ are taken out or put in. Written anew as a whole (innerHTML), every picture of it loaded again, and
// each write was a new page to an iPhone, whose scroll went up and down for it while one read back.
// A line is known by the HTML it was written from: what happened to it since (a card opened, a picture that didn't load
// taken away) stays as long as the view would write the same.

const written = new WeakMap();       // a line's element → its HTML as written

// What it takes to make box show html: { at, apply }. at: the first line there now that goes or gets a new one before
// it, Infinity when nothing changes; apply() does it
export function changes(box, html) {
  const t = document.createElement("template");
  t.innerHTML = html;
  const next = [...t.content.children].map(el => ({ el, as: el.outerHTML })), old = [...box.children];
  // Those at both ends that stay as they are, then the ones between: each new line the next old one alike
  const same = (o, n) => written.get(o) === n.as;
  let a = 0, z = 0;
  while (a < old.length && a < next.length && same(old[a], next[a])) a++;
  while (z < old.length - a && z < next.length - a && same(old[old.length - 1 - z], next[next.length - 1 - z])) z++;
  const spots = new Map();
  for (let i = a; i < old.length - z; i++) {
    const as = written.get(old[i]);
    if (as === undefined) continue;
    if (spots.has(as)) spots.get(as).push(i); else spots.set(as, [i]);
  }
  let from = a;
  const lines = next.map((n, i) => {
    if (i < a) return old[i];
    if (i >= next.length - z) return old[old.length - next.length + i];
    const at = spots.get(n.as)?.find(k => k >= from);
    if (at === undefined) return n.el;
    from = at + 1;
    return old[at];
  });
  const stays = new Set(lines);
  return {
    at: a === old.length && a === next.length ? Infinity : a,
    apply() {
      for (const el of [...box.childNodes]) if (!stays.has(el)) el.remove();
      let there = box.firstChild;
      lines.forEach((el, i) => {
        if (el === there) { there = there.nextSibling; return; }
        written.set(el, next[i].as);
        box.insertBefore(el, there);
      });
    },
  };
}
