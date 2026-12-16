// A copy the app's Hub sync is still writing (#5239). In the iOS app with a Hub, Tasks, Notes and Inbox are answered
// from its own copy, and a sync pulls a collection's changed files one by one: on opening the app after a while away
// (the computer off, its day's changes on the Hub) the home's Tasks tile looked every 5 s at a copy half written and
// drew each step, rows coming, going and moving several times. The app's answer says `sync.syncing` while its sync is
// at that collection (protocol.md › The Tasks view): the page then keeps what it shows and draws the copy once the
// pull is through. A page with nothing shown yet takes the copy as it is, and a read asked for whole (no version:
// the first, a change made here, another search) is never held, so the page's own changes show at once. A long first
// sync (thousands of notes) still shows its progress every HOLD_MS. An app without the field holds nothing.

const HOLD_MS = 20000;

// One per collection's data: held(got, data) is true when this answer is to be left unshown (data keeps its version,
// so the next look asks again)
export function holder() {
  let since = 0;
  return (got, data) => {
    if (got.same || !got.sync?.syncing || !data.loaded || !data.version) { since = 0; return false; }
    since ||= Date.now();
    if (Date.now() - since < HOLD_MS) return true;
    since = 0;
    return false;
  };
}
