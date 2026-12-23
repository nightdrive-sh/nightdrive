// The drawer's step in the browser's history (ask.js, #5789): Back closes it, and the view under it keeps its own steps.
// Its state is the view's with ask: true (as lightbox.js's with lbox). The views don't know of it, and one may still move
// while it is open: a message's page that comes, an iPad turned (its page becomes a pane), a session that ends. So while
// it is up their steps go under it: one they push goes below the drawer's, and one they take back is theirs, not the
// drawer's, which is put on top again (moved). The picture viewer's steps are over the drawer's, and stay so.
const H = History.prototype;
let under = "";         // the state it is over (JSON)
let moving = false;     // the view under it goes back: the popstate that comes is the view's

const onTop = () => !!history.state?.ask && !history.state.lbox;

export function take() {
  if (!history.state?.ask) {
    under = JSON.stringify(history.state);
    H.pushState.call(history, { ...history.state, ask: true }, "");
  }
  history.back = () => history.go(-1);
  history.go = n => {
    if (n < 0 && onTop()) { moving = true; n -= 1; }
    H.go.call(history, n);
  };
  history.pushState = (state, ...rest) => {
    if (onTop() && !state?.ask) {
      H.replaceState.call(history, state, ...rest);
      under = JSON.stringify(state);
      state = { ...state, ask: true };
    }
    H.pushState.call(history, state, ...rest);
  };
}

// The drawer closed: the history is the views' again
export function release() {
  moving = false;
  delete history.back; delete history.go; delete history.pushState;
}

// The drawer's own step back; false when it has none
export function leave() {
  if (!history.state?.ask) return false;
  H.back.call(history);
  return true;
}

// At a popstate: whether the view under it went back (asked once: take() then puts the drawer's step on again)
export function moved() {
  const was = moving;
  moving = false;
  return was;
}
// ... and whether the page is where the drawer was opened over: nothing for the views to hear
export const atUnder = () => JSON.stringify(history.state) === under;
