// Which Ask Claude conversation the page shows (#5105): the computer's (its state's `ask`) and the Hub's (its
// /api/ask/state, while the computer is off) are two of their own, each a Claude session on its machine, never one
// carried over to the other. The page used to show the one it could reach, so a computer woken for a moment put its
// days-old conversation in place of the Hub's that was going on, and took it back as it slept again. Now the newest
// wins, by its last change: a conversation going on stays in view as the other machine comes and goes, and one
// going on at both at once (a request at the desk while the phone talked to the Hub) is the one last used.
// Pure, for askdata.js and its test (askpick_test.py).

// A conversation's last use in ms: when its last request was made (`turn`), else its events' last write or its last
// turn's end, which move when a cut-off turn gets its end written long after (the machine woken); 0 for none
export const lastChange = a => !a?.id ? 0 : Number(a.turn) > 0 ? Number(a.turn)
  : Math.max(Number(a.at) || 0, Number(a.ended) || 0);

// "computer", "hub" or "": the newest of the two; a tie goes to the one requests reach now (`route`)
export function pick(computer, hub, route = "") {
  const c = lastChange(computer), h = lastChange(hub);
  if (!c && !h) return "";
  if (c === h) return route || "computer";
  return c > h ? "computer" : "hub";
}

// What the page keeps of a conversation it no longer reaches: enough to order it and for the tile's line
export function brief(a) {
  if (!a?.id) return null;
  return { id: String(a.id), at: Number(a.at) || 0, ended: Number(a.ended) || 0, turn: Number(a.turn) || 0,
           status: String(a.status || "") };
}

// The shown conversation's entries, kept for when its machine can't be reached (a page opened then): the latest ones
// within `most` characters of JSON, the oldest dropped first
export function trim(entries, most) {
  let list = Array.isArray(entries) ? entries : [];
  while (list.length > 1 && JSON.stringify(list).length > most) list = list.slice(Math.ceil(list.length / 4));
  return JSON.stringify(list).length > most ? [] : list;
}
