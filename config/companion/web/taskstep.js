// Tasks' pages as steps in the browser's history (#6030): a list over the first page, a task's page, a project
// manager's. Back, and the browser's own swipe (the iOS app's, where the page's is off: swipe.js), then take one page
// off as the page's ← does; they left Tasks for the home from however deep. The step's state is Tasks' own (home.js)
// with how many pages are open: { app: "tasks", at: 2 }. The pages are the truth (pageslide.js), the history follows.
import { depth, popTop } from "./pageslide.js";

export function pageSteps(main) {
  // The step the page is at; null while another view's is on top (a session's, the picture viewer's), which comes back here later, and once
  // the home shows, whose way back is under way (home.js goHome)
  const at = () => history.state?.app === "tasks" && !history.state.lbox && !document.body.classList.contains("at-home") ? history.state.at || 0 : null;
  let going = false;      // a step back asked for by follow(), its popstate still to come
  let behind = false;     // pages came or went under another view: the history follows once that has gone

  // Pages came or went by themselves: the history is brought to as many
  function follow() {
    const now = at(), pages = depth(main);
    if (now === null) behind = true;
    if (now === null || going) return;
    behind = false;
    for (let i = now + 1; i <= pages; i++) history.pushState({ app: "tasks", at: i }, "");
    if (pages < now) { going = true; history.go(pages - now); }
  }

  addEventListener("popstate", () => {
    const own = going;
    going = false;
    const to = at();
    if (to === null) return;
    // Back: the pages over that step go. One further than the pages (Forward, or a page that went while another view
    // was over Tasks) isn't there any more, so the history comes back
    if (!own && !behind) while (depth(main) > to && popTop(main));
    follow();
  });

  return { follow, back: () => { if (at() > 0) history.back(); else popTop(main); } };
}
