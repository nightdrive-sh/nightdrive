// The home's Today tile (home.js, #4282): tall, today's events from the computer's Calendar inside (#4286 fills them,
// from #4284's GET /api/calendar/today); drawn only when the computer has the Calendar plugin. Its title has the day,
// as "Today · Thu 3", in English as the page's other words.
import { tallHtml, put } from "./tile.js";

const day = () => {
  const d = new Date();
  return `${d.toLocaleDateString("en", { weekday: "short" })} ${d.getDate()}`;
};

export const todayTile = {
  id: "today", name: "Today", size: "tall", plugin: "calendar",
  html: () => tallHtml("Today"),
  // the title again each time, so it turns at midnight with the next state
  render: el => put(el, ".tile-title", `Today · ${day()}`),
};
