// Reader's stories, made up with their feeds. p: a paragraph, h: a heading, img: the story's picture
var STORIES = [
  { feed: "Northern Trails", ago: "1 h", title: "The hut at the end of the winter road", later: true, img: true,
    lead: "Every January a road appears across the lake, and with it the way to a hut that has no other.", text: [
    "p Every January a road appears across the lake. Nobody builds it, exactly. The ice thickens, someone drives a snowmobile over it with a drill, and a week later there are spruce branches stuck in the snow every fifty metres, all the way to the far shore.",
    "p At the end of it stands a hut with eight bunks, a stove and a guest book that goes back to 1961. For ten months of the year the only way in is a day's walk through bog. In winter it takes two hours on skis, and people who would never walk through a bog come to drink their coffee there.",
    "h Who marks the road",
    "p The branches are the work of three neighbours who have done it since the last of the old keepers moved to town. They carry a drill, a tape measure and a thermos. Fifteen centimetres is enough for a skier. They wait for thirty.",
    "p “You learn to listen,” says the eldest of them. “Good ice talks all the time. It is when it goes quiet that you should turn round.” The others nod, in the manner of people who have heard this before and have also turned round.",
    "p The line changes a little each year. There is a current by the island, and a spring near the northern shore keeps a dark patch open in the coldest weeks. The branches go round both in a wide bend, which newcomers always want to cut across. The guest book has a page for those who did.",
    "h Eight bunks, no booking",
    "p There is no booking. If the hut is full, you sleep on the floor; if the floor is full, somebody gets up and makes room by the stove. The rule on the door says only that whoever comes last is fed first.",
    "p Firewood is cut in the autumn and carried over by sled once the road is open. The amount is always the same, four cubic metres, and in sixty years it has run out twice. Both times the next party found a note of apology and, under it, a saw.",
    "p We arrived in the blue light of the afternoon, with snow falling so slowly that it seemed undecided. There was smoke from the chimney, and a row of skis against the wall. Someone had already put the pot on.",
    "h Until the branches fall",
    "p By the end of March the sun has eaten the snow around each branch, and they begin to lean. When the first one falls, the neighbours ski out a last time and collect the rest. They say it is so that nobody follows an old road onto new water.",
    "p Then the hut is quiet until the next one, except for the walkers, who come through the bog in July, wet to the knee, and wonder in the guest book why anyone would put a house here."] },
  { feed: "Small Machines", ago: "2 h", title: "Why your next clock should be slow", lead: "A display that changes once a minute asks for nothing in between.", text: [
    "p A display that changes once a minute asks for nothing in between. That is the whole case for slow screens, and it is a better one than battery life.",
    "p We put one on a shelf for a month. It showed the time, the weather and the next thing in the calendar. By the second week nobody in the house picked up a phone to see any of the three.",
    "p It was wrong now and then: the weather was an hour old, or a meeting had moved. What helped was one small line that said when it had last asked. A screen that says how old its news is can be trusted with old news."] },
  { feed: "The Kitchen Notebook", ago: "3 h", title: "Rye bread in three days, most of them spent waiting", lead: "The dough does the work. Your part is to leave it alone.", text: [
    "p The dough does the work. Your part is to leave it alone, which turns out to be the hard bit.",
    "p On the first evening, stir the starter into warm water and enough rye flour to make a porridge. On the second, add flour and salt. On the third, shape it, wait once more, and bake it hot for ten minutes and gently for an hour.",
    "p Then wait a day before you cut it. Nobody does."] },
  { feed: "City Desk", ago: "4 h", title: "Night trams return to the harbour line in March", lead: "The last departure moves from midnight to half past one.", text: [
    "p Night trams return to the harbour line in March, after two years of replacement buses. The last departure moves from midnight to half past one, with a tram every twenty minutes.",
    "p The stop by the fish market stays closed until its new platform is finished in the summer."] },
  { feed: "Open Shelf", ago: "5 h", title: "A library lends its first telescope, and gets it back", lead: "The waiting list is now longer than the winter.", later: true, text: [
    "p The telescope came home on a Tuesday, in its case, with a drawing of Saturn tucked under the strap. The waiting list is now longer than the winter.",
    "p The library had expected it to be broken within a week. Instead it has been out forty times. The next purchase, by popular request, is a second telescope."] },
  { feed: "Small Machines", ago: "7 h", title: "Repairing a radio older than its owner", lead: "Four capacitors, one cold joint and an afternoon.", read: true, text: [
    "p Four capacitors, one cold joint and an afternoon. The radio had been silent since a house move in the eighties, and nobody had the heart to throw it out.",
    "p It now plays one station, very warmly."] },
  { feed: "Northern Trails", ago: "9 h", title: "Waxing for snow that can't make up its mind", lead: "At zero degrees everyone is right for ten minutes.", text: [
    "p At zero degrees everyone is right for ten minutes. Then the sun moves, and the snow with it.",
    "p Bring two waxes, start with the harder one, and don't take advice from anyone going downhill."] },
  { feed: "City Desk", ago: "11 h", title: "The river has frozen, says the man who checks", lead: "He has measured it from the same bridge since 1988.", saved: true, text: [
    "p The river has frozen, says the man who checks. He has measured it from the same bridge since 1988, and writes the date on the wall of his boathouse.",
    "p This year's is the ninth latest on the wall. The wall, he adds, has room for about thirty more."] }
];
