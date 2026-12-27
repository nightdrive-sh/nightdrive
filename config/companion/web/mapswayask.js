// Who finds an open route's ways in the Maps view (#6114): the computer, with Maps' own code (POST /api/maps/route, lib/mapsroute.py), which knows
// the user's car, the traffic and how a way picked is kept to. When it doesn't answer, the device asks the route service itself
// (mapsvalhalla.js), and the answer says so (by: "device").
import { store, timeout } from "./api.js";
import * as V from "./mapsvalhalla.js";

const ON_MS = 45000, OFF_MS = 4000;        // the computer's own limit is 40 s; one that seems off is tried all the same, but not waited for

export const heads = { "Content-Type": "application/json", "X-Companion": "1" };
async function computer(q, signal) {
  const late = timeout(store.online ? ON_MS : OFF_MS), end = new AbortController(), stop = () => end.abort();
  signal.addEventListener("abort", stop);
  late?.addEventListener("abort", stop);
  try {
    const r = await fetch("/api/maps/route", { method: "POST", headers: heads, body: JSON.stringify(q), signal: end.signal });
    const answer = await r.json();
    if (r.ok && answer.routes?.length) return { ...answer, by: "computer" };
    // What it says no to is final: too far, no road there. 409: the recorded demo's, to anything
    if ([400, 409].includes(r.status)) return { trouble: answer.error || "No route found." };
  } catch { /* off, or it hung */ } finally { signal.removeEventListener("abort", stop); }
  return null;
}

// q: { places: [{ lat, lng } …], mode, hold (the way picked's, or null), now }. → { routes, held, car, traffic, by }; throws what is to be said
export async function ways(q, signal) {
  const got = await computer(q, signal);
  if (signal.aborted) throw new DOMException("", "AbortError");
  if (got?.trouble) throw new Error(got.trouble);
  if (got) return got;
  try { return { routes: await V.find(q, signal), held: null, car: null, traffic: null, by: "device" }; }
  catch (e) {
    if (e.away) throw new Error("Finding a route needs your computer or an internet connection, and neither answers. Directions still opens it in your maps app.");
    throw e;
  }
}
