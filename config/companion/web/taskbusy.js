// A task's action on its way (#6199): Land, Accept plan, Later, Done and Open again, wherever its button is (a task's page,
// a row, a run's view, an Inbox message). Pressed, the button turns (busy). Refused, it is itself again at once. Gone
// through, it says so (did) until the page has drawn what came of it: without that it was an ordinary button again for the
// second or two the new state took, as if the press had done nothing. How a button looks in each: busypill.js.

const RESULT_MS = 1200;        // the result is read even when the new state is there at once
const SETTLE_MS = 60000;       // and gives way after this, new state or not (the app's copy gets it through the Hub)
const LOOK_MS = 150;
const acts = new Map();        // "key what" → { did, at }

const name = (key, what) => key + " " + what;
export const acting = (key, what) => acts.get(name(key, what)) || null;
// Any of them on its way: the task's other buttons wait for it
export const working = key => [...acts].some(([k, a]) => !a.did && k.startsWith(key + " "));

export function begin(key, what) {
  const act = { did: false, at: 0 };
  acts.set(name(key, what), act);
  return act;
}

// Refused, or nothing to say of it: the button as the task's state has it. A newer press of it stands
export function drop(key, what, act = acting(key, what)) {
  if (act && acting(key, what) === act) acts.delete(name(key, what));
}

// Gone through. redraw(): draws the button again, called once the result has been read and settled() says that the
// new state is there
export function went(key, what, act, redraw, settled = () => true) {
  act.did = true;
  act.at = Date.now();
  const look = () => {
    if (acting(key, what) !== act) return;
    const ms = Date.now() - act.at;
    if (ms < RESULT_MS || (ms < SETTLE_MS && !settled())) return setTimeout(look, LOOK_MS);
    drop(key, what, act);
    redraw();
  };
  setTimeout(look, RESULT_MS);
}
