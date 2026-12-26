// The Maps view's requests to the map services (#6020): the tiles (OpenFreeMap), the search (Photon), a place's details
// (Nominatim) and the charging points (Fintraffic, #6021), straight from the device, so the map works with the computer off.
// They are made in a sandboxed frame. A fetch says in its Origin header which page asks, and this page's address is the
// computer's name in the user's tailnet (nightdrive://laptop.tail1234.ts.net-8443 in the app), which is nobody else's to
// know; a sandboxed frame's origin is "null". There is no referrer either. The frame can read nothing of the page's.
const TIMEOUT_MS = 10000;
let frame = null;          // a promise of the frame's window
let last = 0;
const waiting = new Map();  // id → what to do with its answer

function open() {
  return frame ??= (async () => {
    const script = await (await fetch("/mapsframe.js")).text();
    const el = document.createElement("iframe");
    el.setAttribute("sandbox", "allow-scripts");
    el.setAttribute("aria-hidden", "true");
    el.tabIndex = -1;
    el.style.cssText = "position:fixed;width:0;height:0;border:0;visibility:hidden";
    el.srcdoc = `<!doctype html><script>${script}</script>`;
    const ready = new Promise((yes, no) => {
      const late = setTimeout(() => no(new Error("The map's frame didn't start")), TIMEOUT_MS);
      addEventListener("message", e => {
        if (e.source !== el.contentWindow || !e.data) return;
        if (e.data.ready) { clearTimeout(late); return yes(el.contentWindow); }
        waiting.get(e.data.id)?.(e.data);
      });
    });
    document.body.append(el);
    return ready;
  })().catch(e => { frame = null; throw e; });
}

// → { status, body (an ArrayBuffer) }; status 0 when it couldn't be reached. headers: the app's name, for a service that asks for one
export async function request(url, { headers = {}, signal, ms = TIMEOUT_MS } = {}) {
  let to;
  try { to = await open(); } catch { return { status: 0 }; }
  if (signal?.aborted) return { status: 0 };
  const id = ++last;
  return new Promise(done => {
    const stop = () => { to.postMessage({ id, stop: true }, "*"); end({ status: 0 }); };
    const late = setTimeout(stop, ms);
    const end = answer => {
      clearTimeout(late);
      signal?.removeEventListener("abort", stop);
      if (waiting.delete(id)) done(answer);
    };
    waiting.set(id, end);
    signal?.addEventListener("abort", stop);
    to.postMessage({ id, url, headers }, "*");
  });
}
