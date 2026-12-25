// What the Maps view's sandboxed frame runs (mapsnet.js, #6020): it fetches from the map services for the page. As a script in
// the frame's own markup, allowed there by its hash (server.py's Content-Security-Policy), so it is a plain one, not a module.
// It takes requests from the page over it alone, and which addresses it can reach is the policy's to say.
const going = new Map();
addEventListener("message", async e => {
  if (e.source !== parent) return;
  const { id, url, agent, stop } = e.data;
  if (stop) return going.get(id)?.abort();
  const end = new AbortController();
  going.set(id, end);
  try {
    const r = await fetch(url, { headers: agent ? { "User-Agent": agent } : {}, credentials: "omit",
                                 referrerPolicy: "no-referrer", signal: end.signal });
    const body = await r.arrayBuffer();
    parent.postMessage({ id, status: r.status, body }, "*", [body]);
  } catch {
    parent.postMessage({ id, status: 0 }, "*");
  }
  going.delete(id);
});
parent.postMessage({ ready: true }, "*");
