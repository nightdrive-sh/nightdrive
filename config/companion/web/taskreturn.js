// Tasks over the page's own Reload (returnto.js, #6129): the lists that lay over one another on a phone, the project
// manager's page and the tasks' pages, each a step in the history as before (taskstep.js), so Back goes page by page.
// What isn't there any more is left out with what lay over it: the list under it shows.
import { openDetail } from "./detail.js";
import { app, openApp } from "./home.js";
import { returning, returningToo, until } from "./returnto.js";
import { data, findTask } from "./taskdata.js";
import { halfWritten } from "./taskthread.js";

// The session's view a page was opened from, which its Back opens again (tasks.js), as it can be kept: by its id
const againTo = (session, over) => session ? Object.assign(() => {
  if (over && over !== "tasks" && over !== "home") openApp(over);
  openDetail(session);
}, { session, over }) : null;

// t: tasks.js's own: its pages (page, pm), enter(), setView(id), openPage(task, from, again), model(), now() (the lists
// and what the first task was opened from), unfold(ids)
export function tasksReturn(t) {
  // Before the pages, whose fields take them as they open: kept though the user goes elsewhere before they have
  returningToo("tasks' words", {
    now: () => [...halfWritten, ...[t.pm.now()?.thread, ...(t.page.now()?.pages || []).map(p => p.thread)]
      .filter(x => x?.draft.words.trim()).map(x => [x.uid, x.draft.words])],
    open: kept => { for (const [uid, words] of kept) halfWritten.set(uid, words); },
  });
  returning("tasks", {
    on: s => s.app === "tasks",
    now: () => app() === "tasks" && ({ ...t.now(), pm: t.pm.now(), tasks: t.page.now() }),
    async open({ views, opened, from, session, over, pm, tasks }) {
      t.enter();
      t.unfold(opened);
      for (const id of views) if (id) t.setView(id);
      if (!pm && !tasks) return;
      if (!await until(() => data.loaded && t.model())) return;
      const list = pm && t.model().lists.find(l => l.id === pm.list);
      if (list) { t.pm.open(list); t.pm.put(pm); }
      if (!tasks) return;
      for (const [i, p] of tasks.pages.entries()) {
        const row = await known(p);
        if (!row) return;
        const again = againTo(p.session, p.over);
        if (i) t.page.open(row.uid, tasks.from, t.model(), { then: again });
        else if (list) t.page.open(row.uid, tasks.from, t.model(), { over: t.pm.hold() });
        else t.openPage(row, from, from ? againTo(session, over) : again);
      }
      t.page.put(tasks.pages);
    },
  });
}

// The task, one done long ago too, which the lists don't have (taskdata.js old)
async function known({ uid, number }) {
  const t = data.tasks.find(x => x.uid === uid);
  if (t || !number) return t;
  try { return await findTask(Number(number)); } catch { return null; }
}
