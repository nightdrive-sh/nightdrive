// An element's inside made to match new HTML with its elements kept where they are of the same kind (#5741). A click is
// lost when the button under the finger is replaced between touching it and letting go, as innerHTML does: Podcasts' bar
// changes by itself a moment after Play (loading, then playing), just when it is tapped.
//
// An inline style the new HTML doesn't have stays: it is set by what runs on the page (a progress line's width).
export function morph(box, html) {
  const t = document.createElement("template");
  t.innerHTML = html;
  children(box, t.content);
}

function children(to, from) {
  const have = [...to.childNodes], want = [...from.childNodes];
  want.forEach((w, i) => {
    const h = have[i];
    if (!h) to.append(w);
    else if (h.nodeType !== w.nodeType || h.nodeName !== w.nodeName) h.replaceWith(w);
    else if (h.nodeType === Node.ELEMENT_NODE) { attributes(h, w); children(h, w); }
    else if (h.data !== w.data) h.data = w.data;
  });
  have.slice(want.length).forEach(h => h.remove());
}

function attributes(to, from) {
  for (const a of [...to.attributes]) if (a.name !== "style" && !from.hasAttribute(a.name)) to.removeAttribute(a.name);
  for (const a of from.attributes) if (to.getAttribute(a.name) !== a.value) to.setAttribute(a.name, a.value);
}
