// The routes saved in Maps (#6083, #6114), the same ones here and on the computer: named, saved and removed through it (POST /api/maps/saveroute,
// removeroute), as they are files of its own the Hub carries on. So a change needs the computer; without it they open (mapsway.js) from the
// list kept here (mapsdata.js). The sheet is the desktop's RouteNamePanel.
import { esc, sheet, timeout, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { setRoutes } from "./mapsdata.js";
import { heads } from "./mapswayask.js";

const WAIT_MS = 45000;
const many = r => r.places.length > 2 ? `${r.places.length - 2} stop${r.places.length > 3 ? "s" : ""}` : "";
export const rowOf = r => ({ name: r.name, glyph: "route", kind: "Saved route", brief: many(r) });

// → the computer's answer, or null when it was said why there is none
async function send(what, body) {
  let answer = {}, ok = false;
  try {
    const r = await fetch(`/api/maps/${what}`, { method: "POST", headers: heads, body: JSON.stringify(body), signal: timeout(WAIT_MS) });
    answer = await r.json();
    ok = r.ok;
    if ([502, 503].includes(r.status)) answer = {};
  } catch { /* off */ }
  if (ok && Array.isArray(answer.routes)) { setRoutes(answer.routes); return answer; }
  toast(answer.error || "Saved routes are on your computer, which doesn't answer. Try again once it is on.", true);
  return null;
}
const newKey = () => [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, "0")).join("");

export async function remove(d) {
  const got = await send("removeroute", { key: d.key });
  // Gone already, its answer lost the time before: what the page had of it goes back
  if (got) toast(`${d.name} removed from Routes`, false, { label: "Undo", run: () => send("saveroute", got.removed || d) });
  return !!got;
}

// d: the saved one that is open, null for a new route; altered: it has been changed since; given: the route itself ({ places, mode, pick, start, winter, way, enough }).
// then(key): saved, under that key. note: what to say of it besides
export function openSave({ d, altered, given, title, note = "", then }) {
  const s = sheet(`<form class="mv-edit" action="#">
      <div class="row"><span class="sec">${!d ? "Save route" : altered ? "Save changes to the route" : "Saved route"}</span></div>
      <input type="text" name="name" maxlength="200" aria-label="Name" placeholder="Name" autocomplete="off" enterkeyhint="done" value="${esc(d?.name || title)}">
      <div class="row">${d ? `<button type="button" class="pill quiet danger" data-remove aria-label="Remove">${glyph("trash-2")}</button>` : ""}
        <span class="spacer"></span><button type="button" class="pill" data-cancel>Cancel</button>${d && altered ? '<button type="button" class="pill" data-new>Save as new</button>' : ""}
        <button class="pill main">Save</button></div></form>`, { cls: "small", hold: () => busy || name.value !== (d?.name || title) });
  const form = s.el.querySelector("form"), { name } = form.elements, key = newKey();        // one: pressed again after a lost answer it is the same route
  let busy = false;
  async function save(fresh) {
    const words = name.value.trim();
    if (!words) return name.focus();
    if (busy) return;
    busy = true;
    const old = fresh ? null : d;
    // One as it was saved is only named: the route itself may have been changed on the computer since
    const got = await send("saveroute", { key: old?.key || key, name: words, ...(!old || altered ? given : {}) });
    busy = false;
    if (!got) return;
    s.close();
    then(got.saved.key);
    toast((old ? "Saved" : `${got.saved.name} saved to Routes`) + note, false,
          { label: "Undo", run: () => old ? send("saveroute", altered ? old : { key: old.key, name: old.name }) : send("removeroute", { key: got.saved.key }) });
  }
  form.addEventListener("submit", e => { e.preventDefault(); save(false); });
  form.querySelector("[data-new]")?.addEventListener("click", () => save(true));
  form.querySelector("[data-cancel]").onclick = s.close;
  form.querySelector("[data-remove]")?.addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    const gone = await remove(d);
    busy = false;
    if (gone) s.close();
  });
}
