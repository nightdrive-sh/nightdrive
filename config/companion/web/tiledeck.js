// The home's Now playing tile (home.js, #4282): low, what Deck plays on the computer with its buttons (#4288 fills it
// from #4287's GET /api/deck); drawn only when the computer has Deck. It plays there, so it dims with the computer off.
import { lowHtml } from "./tile.js";

export const deckTile = {
  id: "deck", name: "Now playing", size: "low", plugin: "deck", computer: true,
  html: () => lowHtml("music", "Now playing"),
  render: () => {},
};
