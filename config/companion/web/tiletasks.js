// The home's Tasks tile (home.js, #4282): tall, with Needs you's rows inside (#4283 fills them) and the count of what
// is due today at its foot, from the app's own copy too (taskdata.js), so it works with the computer off. A tap opens
// the Tasks view, as its card did (#4189).
import { tallHtml, put } from "./tile.js";
import { data as tasks, onTasks, todayCount } from "./taskdata.js";

function due() {
  if (!tasks.loaded) return "";
  const n = todayCount();
  return n ? `<span class="due"><b>${n}</b> due today</span>` : "<span>Nothing due today</span>";
}

export const tasksTile = {
  id: "tasks", name: "Tasks", size: "tall", app: "tasks", on: [onTasks],
  html: () => tallHtml("Tasks · Needs you"),
  render: el => put(el, ".tile-foot", due()),
};
