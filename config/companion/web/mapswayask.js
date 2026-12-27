// Who finds an open route's ways in the Maps view (#6114): the computer, with Maps' own code (POST /api/maps/route, lib/mapsroute.py), which knows
// the user's car, the traffic and how a way picked is kept to. When it doesn't answer, the device asks the route service itself
// (mapsvalhalla.js), and the answer says so (by: "device").
import { store, timeout } from "./api.js";
import * as V from "./mapsvalhalla.js";

const ON_MS = 45000, OFF_MS = 4000;        // the computer's own limit is 40 s; one that seems off is tried all the same, but not waited for

export const heads = { "Content-Type": "application/json", "X-Companion": "1" };
// A request to the computer: { ok, status, answer }, or null when it is off, hung, or the signal ended it
async function post(what, body, signal) {
  const late = timeout(store.online ? ON_MS : OFF_MS), end = new AbortController(), stop = () => end.abort();
  signal.addEventListener("abort", stop);
  late?.addEventListener("abort", stop);
  try {
    const r = await fetch(`/api/maps/${what}`, { method: "POST", headers: heads, body: JSON.stringify(body), signal: end.signal });
    return { ok: r.ok, status: r.status, answer: await r.json() };
  } catch { return null; } finally { signal.removeEventListener("abort", stop); }
}
// What it says no to is final: too far, no road there. 409: the recorded demo's, to anything
const refused = got => [400, 409].includes(got?.status);
async function computer(q, signal) {
  const got = await post("route", q, signal);
  if (got?.ok && got.answer.routes?.length) return { ...got.answer, by: "computer" };
  return refused(got) ? { trouble: got.answer.error || "No route found." } : null;
}

// What only the computer knows: a stop suggested on the way, and where to charge (lib/mapssuggest.py, #6115); throws what is to be said
export const AWAY = "Suggesting a stop needs your computer, which doesn't answer.";
export async function told(what, body, signal) {
  const got = await post(what, body, signal);
  if (signal.aborted) throw new DOMException("", "AbortError");
  if (got?.ok) return got.answer;
  throw new Error(refused(got) && got.answer.error || (got?.status === 502 && got.answer.error ? "Your computer couldn't find one now. Try again." : AWAY));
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
