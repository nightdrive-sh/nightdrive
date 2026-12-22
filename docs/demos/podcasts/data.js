// Made-up podcasts for the demo: every name, maker and episode here is invented. The first ones are subscribed; the rest
// are what the search and Claude's suggestions find. An episode is "Title|what it is about", the newest first.
"use strict";
const NOW = new Date(2026, 11, 23, 9, 0), DAY = 864e5;      // the demo's own "now", so its pictures stay the same
const PODS = [
  { id: "save", name: "Save Point Stories", by: "Fogbank Audio", cat: "Games", sub: 1, ago: 0, every: 7, len: 52, look: ["#25104a", "#f7c65b", "#e0567a", "pixel"],
    about: "One game a week and the people who couldn’t put it down: the glitch that became a rule, the boss nobody beat.",
    eps: ["The door that never opened|For eleven years players looked for a way through one painted door. We asked the person who painted it.", "Forty hours in the tutorial|Some people never leave the first village. They are having a lovely time.", "A map drawn by hand|Before guides there was squared paper, a pencil and a patient little sister.", "The last arcade in town|Two machines, one owner, and a high score from 1989 that still stands."] },
  { id: "engines", name: "Small Engines", by: "Ulla & Otso", cat: "Science", sub: 1, ago: 0, every: 7, len: 34, look: ["#0f4c4a", "#f4e3c1", "#f08a4b", "gear"],
    about: "How ordinary things work, taken apart on a kitchen table. No question is too small, and most screws go back in.",
    eps: ["Why zips bite|A zip is a row of tiny hooks and one very stubborn wedge.", "The fridge is a pump for heat|It doesn’t make cold. It moves the warm somewhere else, usually behind the fridge.", "Clocks that lose time|A minute a day, always in the same direction. The reason is the wall.", "What a tap does at night|Drip, and the physics of drip."] },
  { id: "fog", name: "Harbour Fog", by: "Lantern Street", cat: "Fiction", sub: 1, ago: 1, every: 14, len: 41, look: ["#16283f", "#9fc4d8", "#ffd88a", "fog"],
    about: "A mystery in ten parts. A lighthouse goes dark for nine minutes, and a town agrees not to talk about it.",
    eps: ["Part 6: Nine minutes|The keeper’s logbook has a page too many.", "Part 5: The ferry list|Forty-one got on. Forty-two got off.", "Part 4: Salt|Something has been in the boathouse since the storm.", "Part 3: The second lamp|Ines finds out who paid for the repairs."] },
  { id: "bread", name: "Bread at Four", by: "Mill Lane Radio", cat: "Food", sub: 1, ago: 2, every: 7, len: 28, look: ["#f3dfb8", "#7a3e1d", "#c9702e", "loaf"],
    about: "A night baker talks while the dough rests. Recipes, burnt fingers and whoever knocks on the back door.",
    eps: ["Rye for beginners|Sticky is right. Stickier is also right.", "The oven that runs hot|You learn its corners, as you learn a cat.", "Buns for a whole school|Six hundred and twelve, and one without raisins.", "Salt, forgotten|Everyone does it once."] },
  { id: "orbit", name: "The Long Orbit", by: "Perigee Club", cat: "Space", sub: 1, ago: 4, every: 14, len: 63, look: ["#0b0d2a", "#c9b8ff", "#ff7d6b", "orbit"],
    about: "Slow conversations about space with those who point the antennas, sew the suits and wait for the signal.",
    eps: ["Waiting for one bit|A probe says yes or no, once a week. How to live between the answers.", "Sewing for vacuum|Twenty-one layers and a thimble.", "The quiet side of the Moon|The best radio silence there is, and who wants to use it.", "A garden on the way|Lettuce, weightless, is still lettuce."] },
  { id: "kernel", name: "Quiet Kernel", by: "Two Penguins", cat: "Technology", sub: 1, ago: 9, every: 14, len: 47, look: ["#e8e6df", "#22262e", "#4f8f6a", "term"],
    about: "Free software without the shouting. Two old friends, one mailing list, plenty of tea.",
    eps: ["The patch that waited nine years|It was fine all along.", "Naming things, again|A whole hour on one variable.", "Fonts are programs|And some of them know it.", "A laptop from the bin|Six pounds and a new battery."] },
  // Not subscribed
  { id: "boss", name: "The Slow Boss Fight", by: "Second Controller", cat: "Games", ago: 1, every: 7, len: 38, look: ["#3b0d18", "#ffb3a1", "#f4433c", "sword"],
    about: "Three friends finish one hard game together, an hour a week, and are in no hurry at all.",
    eps: ["We go back for the lantern|It was in the first room.", "Everyone’s hands are cold|A chapter in the snow, and tea breaks.", "Eleven tries|The twelfth is next week."] },
  { id: "cart", name: "Cartridge Club", by: "Dust & Contacts", cat: "Games", ago: 3, every: 14, len: 56, look: ["#d9d2e9", "#3d2c63", "#7c5cc4", "cart"],
    about: "A book club for old games: everyone plays the same one for two weeks, then tells how it felt.",
    eps: ["A platformer with no jumping|Half of us hated it. Then the lift arrived.", "Two buttons are enough|What a small pad does to design.", "The manual was the story|Reading on the bus home."] },
  { id: "dice", name: "Dice on the Floor", by: "Table by the Window", cat: "Games", ago: 5, every: 7, len: 74, look: ["#11402b", "#f6efdd", "#e6b13d", "dice"],
    about: "A tabletop adventure played for real, with maps you can follow and a goose that shouldn’t have been there.",
    eps: ["The goose has the key|Of course it does.", "A bridge, politely|Nobody rolls above four.", "Session zero|Who we are and what we’re afraid of."] },
  { id: "tundra", name: "Tundra Notes", by: "Northlight", cat: "Nature", ago: 2, every: 7, len: 22, look: ["#2b5a6b", "#eef5f2", "#a6dba0", "tundra"],
    about: "Field recordings from the far north, and a biologist who whispers so as not to disturb the ptarmigan.",
    eps: ["Ice, talking|A lake at minus thirty makes a sound like a film from the future.", "The fox was here|Reading a morning from the snow.", "Wind without trees|It has nothing to lean on."] },
  { id: "maps", name: "Ledger of Lost Maps", by: "Corner Archive", cat: "History", ago: 6, every: 14, len: 44, look: ["#e9d8a6", "#5a3a1a", "#9b2226", "map"],
    about: "Islands that were never there, streets that moved, and the clerks who had to write it down.",
    eps: ["The island that was a typo|It stayed on the charts for ninety years.", "A border along a hedge|Then the hedge grew.", "Street of no number|The post still finds it."] },
  { id: "satellite", name: "Satellite Lost Property", by: "Perigee Club", cat: "Space", ago: 8, every: 14, len: 31, look: ["#101418", "#8de0ff", "#f5f749", "dish"],
    about: "Every week one object still up there: a glove, a tool bag, a radio someone in a shed can still hear.",
    eps: ["The tool bag|Bright enough to see from a balcony.", "A radio from 1964|It wakes up when the sun hits it.", "The glove|Twenty-eight thousand kilometres an hour."] },
  { id: "midnight", name: "The Midnight Clerk", by: "Lantern Street", cat: "Fiction", ago: 0, every: 7, len: 26, look: ["#20123a", "#ffd0ec", "#7ee0c3", "moon"],
    about: "A hotel desk, a bell, and a guest who checks in every night without ever having left. Short, odd and kind.",
    eps: ["Room nine again|The key is warm.", "A complaint about the sea|It is too close, and closer than yesterday.", "The bell|Nobody rang."] },
  { id: "violin", name: "Second Violin", by: "Green Room", cat: "Music", ago: 3, every: 7, len: 36, look: ["#5b1a2e", "#f7d9c4", "#e39b54", "strings"],
    about: "Music from the middle of the orchestra, by those who never get the tune and hold everything up.",
    eps: ["Counting rests|One hundred and twelve bars of nothing, perfectly.", "The page turn|There is a technique. There is also luck.", "Tuning up|The best minute of the evening."] },
];
// What a word about you is taken to mean (Claude does this for real); `why` is Claude's line on the card
const INTERESTS = [
  { words: /gam|play|pela|boss|arcade/i, label: "games", picks: [["boss", "You asked for games: this one is about playing itself, unhurried, and starts from the beginning."], ["cart", "A new old game every two weeks, close to Save Point Stories, which you already follow."], ["dice", "Games off the screen too: a tabletop story with good sound."]] },
  { words: /space|avaru|star|orbit|rocket/i, label: "space", picks: [["satellite", "Short and exact, by the makers of The Long Orbit."], ["tundra", "Not space, but the same silence: many who like one like the other."]] },
  { words: /myster|story|stories|fiction|scary|detec/i, label: "stories", picks: [["midnight", "From the makers of Harbour Fog, in short parts and with a lighter mood."], ["maps", "True stories that go like mysteries."], ["dice", "A long story made up as it goes."]] },
  { words: /sleep|calm|quiet|natur|walk/i, label: "something calm", picks: [["tundra", "Twenty minutes of the north, hardly any talk."], ["violin", "Soft-spoken, with music between."]] },
];
// Episodes as objects: what the Hub would have fetched
const EPS = [], POD = {}, EP = {};
PODS.forEach((p, n) => {
  POD[p.id] = p; p.sub = !!p.sub;
  p.episodes = p.eps.map((t, i) => {
    const [title, about] = t.split("|"), secs = Math.round((p.len + ((n * 7 + i * 5) % 11) - 5) * 60 + (n * 13 + i * 29) % 60);
    const e = { id: `${p.id}-${i}`, pod: p, title, about, secs, date: new Date(NOW - (p.ago + i * p.every) * DAY - ((n * 37) % 170) * 6e4) };
    EPS.push(e); EP[e.id] = e; return e;
  });
});
EPS.sort((a, b) => b.date - a.date);
