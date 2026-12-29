# Maps

A map of the world from [OpenStreetMap](https://www.openstreetmap.org)'s data, drawn in your desk's colours: the ground and roads follow the theme, and it turns light with a key. Search finds addresses and places as you type, and a place's card has what OpenStreetMap knows of it: opening hours, phone, website. It opens where you left it.

It also finds [services near you](#services-nearby): restaurants, petrol stations, groceries and others, and which are open now.

Your favourites are in the sidebar and on the map, each with its icon (Home a house, Work a briefcase), and under them the [routes you saved](#saved-routes), the same on all your computers with a [Hub](../../docs/hub.md#maps-favourites).

It is on your phone and iPad too, in [Companion](../../docs/companion.md#more-views): the map, the search, services nearby, charging points, road works, your places and routes, which open in Apple Maps or Google Maps for guidance as you go.

It gives directions from one place to another by car, by bike or on foot, step by step, and [suggests a stop](#suggested-stops) on the way: a charger, food or a cafe.

It shows [accidents and road works](#accidents-and-road-works) in Finland, on the map and along a route.

For an electric car it shows Finland's [charging points](#charging-points): their power, which are free now and what they cost, also along a route. Tell it [your car](#your-electric-car), and a route tells how much charge is left on arrival, and [where to charge](#charging-stops) when it isn't enough.

## Home and Work

The first time, Maps asks where you live and where you work. `Esc` skips a question, and it isn't asked again. You can add or change an address later from the top of the sidebar or in ⌘,.

- They come first in the sidebar, and a route's empty end offers them. The search and `maps route home work` know them as *home* or *koti*, *work* or *työ*.
- `⇧H` is the route home, from the open place or one you choose.
- They are two of your [Locations](../../docs/reminders.md#locations), not a list of Maps' own. A Location called home or work that you have gets the address and keeps its name and Wi-Fi networks, so *remind me when I get home* works with your phone too. One set already moves only when you give it another address.
- `d` on the row removes the address, and ⌘Z brings it back. Settings › Network › Locations can do both too, but asks first instead of an Undo.

## Using it

| Keys | |
| --- | --- |
| `/` ⌘F | Search: `↑` `↓` to choose, `⏎` to open; coordinates (`60.17, 24.94`) work too |
| ⌘K | Go to Home, Work, a favourite, a [saved route](#saved-routes), a recent place or a kind of [service](#services-nearby): type a few letters of its name, `Enter`. What nothing there matches is looked up in the search |
| Click | Show what's there |
| Right click on a favourite, Home or Work, on the map or in the sidebar | Its menu: edit, change the address, use for reminders, remove. Elsewhere on the map as a click |
| `c` | Copy the address |
| `w` | Open the website |
| `f` | Save to Favourites, with a name, an icon and a note of your own; on a saved one, edit them or remove it (`r` too). With a route open and no card, [save the route](#saved-routes) |
| `d` | Remove from Favourites (⌘Z undoes it) |
| `a` | Search this area for the same [services](#services-nearby) |
| `⇧O` | Only the services open now |
| `⇧R` | Directions to this place, or choose one ([Routes](#routes)) |
| `Esc` | Close the card, then the services, then the route |
| Arrows | Move the map (`j` `k` down and up) |
| `+` `-` | Zoom in, out |
| `0` | Back to the starting view; again, back to where you were |
| `⇧L` | [My location](#where-you-are); `Esc` hides it |
| `t` | Light or dark map |
| `e` | Show or hide [charging points](#charging-points) |
| `⇧T` | Show or hide [accidents and road works](#accidents-and-road-works) |
| Drag, the wheel or two fingers, a pinch, a double click | Move the map; zoom at the pointer |
| `Tab` or `h` | To the sidebar and back: Favourites, and Recents, the last 20 places (`d` takes one out, ⌘Z puts it back). A long list ends in *More…*, which `Enter` or a click opens |
| `⌥↑` `⌥↓` in the sidebar, or a drag | Move a favourite. Until you move one they are by name; after that a new one goes last. Home and Work stay first |
| ⌘R | Reload the map, and a route or its charging stops that failed |
| ⌘, | Settings: Home's and Work's address, [your electric car](#your-electric-car), the default travel mode, kilometres or miles, the charging points' minimum power and plug, whether Maps may find your location |
| `?` | Maps' keys |

- `maps at 60.17,24.94` opens it at a place; a third number is the zoom (2 the world, 14 a town's streets).
- `maps open "Mannerheimintie 10, Helsinki"` opens it at an address or a place, and `geo:` links from other apps open in it, unless you chose another app for them (Settings › Apps › Default apps).
- `maps search WORDS` lists what it finds, those near where Maps was left first (`--at LAT,LNG` near elsewhere, `--limit N`); `maps here LAT,LNG` tells what is there, and `maps place ID` all of one place. `--json` for scripts.
- **The Launcher's search** (⌘Space) finds your favourites and saved routes, and its last row, *Search Maps for “…”*, looks up what you typed; `Enter` opens a place here, and on that page `Shift+Enter` copies its address. Settings › Launcher › Include Maps favourites turns them off.
- **Favourites** are found in the search by their names too. Your [Locations](../../docs/reminders.md#locations) that have a centre are among them. *Use for reminders* (a right click on a favourite) makes one a Location: Remind and Schedule can then use it, and your phone tells when you come and go. It is changed in Settings › Network › Locations.
- `maps address home` (or `work`) opens the window and asks for that address.
- `maps favourites` lists them as the sidebar has them, Home and Work first (`--json` for scripts). Each is a file in `~/.local/share/nightdrive/maps`, and your own order `order.json` there, readable by you alone.
- `maps routes` lists your [saved routes](#saved-routes) (`--json`), and `maps routes open NAME` opens one.
- `maps route FROM TO` gives the directions in the terminal ([Routes](#routes)).
- **©** in the lower right corner has whose data the map shows, with links. It is open for five seconds, or until you move the map, when Maps opens and when a new source comes along (traffic, charging points, a route).
- **Open now** is told in the place's own time, from its opening hours in OpenStreetMap. Hours it can't be sure of are shown as they are written, and holidays may differ. What is missing or wrong anyone can fix at openstreetmap.org.
- On a first start it opens at Home if you have given it, else at your time zone's city. Where you are is looked up only when [you ask](#where-you-are).
- **What it sends:** the part of the map you look at is fetched from [OpenFreeMap](https://openfreemap.org), which so sees your address and what you look at, as any map's server does. It needs no account or key, and no cookies are kept. What you have looked at stays on the disk (at most 256 MB), so it opens at once the next time. What you type in the search, and roughly where you look (to a kilometre), goes to [Photon](https://photon.komoot.io), also the address you type for Home or Work, though not whose it is; the services are read from the map's own parts, so only the area goes to OpenFreeMap as with the map, and the ids of the 50 nearest to Nominatim for their hours; a [suggested stop](#suggested-stops) is looked for the same way around a few spots of the route, only when you press its button; a place you open or click goes to [Nominatim](https://nominatim.openstreetmap.org), and a route's ends and stops to [FOSSGIS's Valhalla](https://routing.openstreetmap.de/about.html), with Nightdrive's name. The charging points come from [Fintraffic](https://www.digitraffic.fi/en/road-traffic/afir/), the whole country at once, so it doesn't learn where you look; nothing is asked of it until you turn them on, open a charging point's card, ask for them in the terminal or open a route your car's charge isn't enough for. [Accidents and road works](#accidents-and-road-works) come from it too, again the whole country at once, while Maps is open over Finland or has a route by car there; it sees your address on the net and nothing of your route. The names and ids of the Wi-Fi networks around you, and with a mobile modem its cell, go to [BeaconDB](https://beacondb.net/privacy) when you ask [where you are](#where-you-are), if you have allowed it. None of them gets anything about you beyond your address on the net. In Companion the phone asks OpenFreeMap, Photon, Nominatim and, for the charging points, Fintraffic itself, without telling them your computer's name; accidents, road works, routes and suggested stops it gets from your computer. Only when the computer doesn't answer does the phone send a route's ends and stops to FOSSGIS's Valhalla itself, with Nightdrive's name and nothing of you. A route from the phone's *My location* goes the same way, and its answer isn't kept, nor is anything looked up for a stop on it. Their answers are kept in `~/.cache/nightdrive/maps`, Recents and the favourites as last seen in `~/.local/state/maps`.

## Services nearby

The empty search (`/`) has a button for each kind: restaurants, cafes, petrol stations, groceries, pharmacies, parking, hotels, cash machines and toilets, and the [charging points](#charging-points). `↓` and `→` choose, `⏎` picks. Those you pick most on this computer come first, *More…* opens the rest, and with [your electric car](#your-electric-car) chosen the charging points are always among the first. Typing a kind's name does too, in English or Finnish (*petrol station*, *huoltoasema*, *bensa*).

- All in the map's view are on the map, those closed now faint, and the 50 nearest in the sidebar. The distance is from you when [your location](#where-you-are) is on the map, else from its middle.
- Once the map shows somewhere else, *Search this area* (`a`) looks there. Too large an area has to be zoomed in first, which the same button does.
- *Open now* (`⇧O`) hides those known to be closed. Hours come for the 50 nearest, and many places have none in OpenStreetMap: those stay, as *Hours unknown*. Private car parks are left out where that is known.
- `maps search --kind restaurant` lists the nearest in the terminal, up to 3 km away: `cafe`, `fuel`, `grocery`, `pharmacy`, `parking`, `hotel`, `atm`, `toilets`; `--open`, `--at LAT,LNG`, `--limit N`, `--json`.

## Where you are

`⇧L`, or the locate button, moves the map to where the computer is. It is read once for each press, not followed, and goes off the map in 10 minutes.

- **On the Wi-Fi of one of your [Locations](../../docs/reminders.md#locations)** that has an address or a centre, that is where you are: the dot has the Location's name, and nothing is sent anywhere.
- **Elsewhere** it is looked up with [GeoClue](https://gitlab.freedesktop.org/geoclue/geoclue), Fedora's location service. It sends the names and ids of the Wi-Fi networks around you, and with a mobile modem its cell, to BeaconDB (or the service set in `/etc/geoclue`), which sees your address on the net too. Maps asks you before the first time, and ⌘, › Find my location changes the answer, on all your computers.
- The circle is as wide as the answer is sure of. Known only to kilometres, as without Wi-Fi or where BeaconDB doesn't know the networks, it has no dot, and a card says so.
- It isn't kept: Maps opens next where the map was before, and Recents don't have it. A route's empty *From* offers *My location*, and that route goes to Valhalla, its answer to the cache, as any.
- `maps where` tells it in the terminal (`--json` for scripts).
- GeoClue answers only while an agent of its own runs, which lets other programs ask too. Maps starts it for the lookup and ends it after.

## With Claude

Claude finds places and their opening hours, the nearest of a kind ("which pharmacy near the station is open?"), charging points ("where can I charge at 150 kW on the way to Jyväskylä?"), and directions ("how long by bike from the station to the stadium?", "does my car get to Tampere on 60 %?", "where should I charge on the way to Rovaniemi?", "where could we eat on the way?"), tells of [accidents and road works](#accidents-and-road-works) ("is there anything on the road to Lahti?"), and saves a place in Favourites, with Undo.

- Your saved routes it doesn't get.
- Your favourites are kept from it until you turn on Settings › Claude › Access › Maps › Your favourites.
- Where your Locations are (Home, Work) and their addresses it never gets, not by a route to one or a favourite saved at one either. Nor does it get where you are now: `maps where` refuses in its shell.

## Routes

*Directions* on a place's card (`⇧R`), or the route button in the search. The end that is missing is asked for: search it, click it on the map, or pick a favourite in the sidebar. The route is then on the map, and in the sidebar its ways, a line each. Under them is a row for each matter of the way picked, closed at first; a click opens one in place of the other: *Charging* with [your electric car](#your-electric-car), [accidents and road works](#accidents-and-road-works) when there are any, and *Steps* (`⇧S`), where a click shows a step's place. Alternative routes, when there are any, are grey: click one, or its row. The one you pick stays when you add stops or charging: the others then fold under it as *Other ways*, which opens them again with how much more or less time each takes. Another one taken there keeps your own stops, and its charging is planned anew.

**Stops:** *Add stop* on a place's card (a charging point's too) puts it where it lengthens the way least; the one in the sidebar is a menu: *A place…* asks for one and puts it last, before the destination, and under it are the [suggested stops](#suggested-stops) and *Return to start*. Drag the rows to order them. The start is A, the stops B, C … and the destination the last letter, the same on the map and over each part of the steps, which tells its own time and distance. A route has at most eight stops. A stop far from the way you picked is driven to from it and back, which can take long: compare *Other ways*. Time spent at a stop isn't counted, except at the [charging stops](#charging-stops) Maps proposed.

**There and back:** *Return to start* in *Add stop*'s menu makes the start the destination too, and the former destination a stop. A place can be on a route again, only not twice in a row; its letters then share one mark on the map (*A, C*).

| Keys | |
| --- | --- |
| `m` | Switch between Car, Bike and Walk. A new route starts with the one last used, or the default chosen in Settings |
| `b` | Reverse the route, its stops too |
| `n` | Add a stop: the open place, or one you choose. Without a route, a new one |
| `⌥↑` `⌥↓` in the sidebar | Move a stop, the start or the destination |
| `d` or a right click in the sidebar | Remove a stop (`⌘Z` brings it back) |
| `⏎` in the sidebar | Choose another place in a stop's stead |
| `1`–`3` | Alternative routes, the best first |
| `j` `k` in the sidebar | Next, previous row; `⏎` picks the route, opens or closes the row, or changes the place |
| `<` `>` | With [your electric car](#your-electric-car): less, more charge at the start |
| `⇧N` | Add all the [charging stops](#charging-stops) proposed |
| `n` `⇧X` `d` | With a charging stop open on the map: accept it, change it to another charger, or remove one on the route. With a [suggested stop](#suggested-stops): accept, change |
| `⇧E` `⇧F` `⇧K` | [Suggest a stop](#suggested-stops): Charge, Food, Cafe |
| `,` `.` | Look earlier, later on the route than the stop suggested |
| `⇧W` | The car's extra consumption in winter on or off |
| `Esc` | Close the route |

- `maps route FROM TO [--via STOP]… [--mode car|bike|foot]` gives the directions (`--charge PERCENT`: [your car's](#your-electric-car) charge at the start; `--no-plan`: without [charging stops](#charging-stops) proposed), by car unless Settings says otherwise, through the stops in the order given; each place is coordinates, `home`, `work`, a favourite's name, or an address or a place. There and back: `maps route home home --via cottage`. `--json` for scripts (`parts`: from each place to the next).
- Times know nothing of the traffic, and there is no guidance as you go. [Accidents and road works](#accidents-and-road-works) on the way have a row under the routes.
- **No public transport yet.**
- The server is a free public one, for fair use: about 1500 km at most by car and 100 km on foot, as the crow flies.

### Saved routes

`f`, or the bookmark over an open route, saves it with a name for the day you go. The saved ones are in the sidebar under Favourites, in ⌘K, in the search and in the Launcher; a right click renames or removes one (`r`, `d`; ⌘Z brings it back).

- **Kept:** the places in order, the stops and what each is charged to, how you go, the way you picked, and with [your electric car](#your-electric-car) the charge at the start and winter's extra, which are set again as it opens (Undo puts back what you had).
- **Opened, it is found anew**, with today's [road works](#accidents-and-road-works). What is otherwise than when you saved it is told: a way that takes 5 minutes (or a twentieth) more or less, a charger that is out of order or gone, a charge that isn't enough any more. Nothing changes by itself: *Update* in *Charging* plans the stops again.
- One you have changed says so by its name; `f` saves the changes, or makes a new one of it.
- **In the car:** [Companion](../../docs/companion.md#more-views) has them on your phone, where you can also make and change them, and opens one with its stops in Apple Maps or Google Maps, which guide you. They go by the stops but find their own way between them.
- A route from *My location* can't be saved: where you are isn't kept.
- Each is a file beside your favourites, readable by you alone, and the same on all your computers with a [Hub](../../docs/hub.md#maps-favourites).

### Suggested stops

*Charging*, *Food* and *Cafe on the way* in an open route's *Add stop* (`⇧E`, `⇧F`, `⇧K`) suggest one good place on the way, not a list to search: it opens on the map with how far along it is, what the trip takes more, and whether it is open when you get there. Nothing goes on the route before **Accept** (`n`).

- Good is little extra time, not known to be closed when you'd arrive if you left now, and a sensible part of the way: about two hours on (a cafe an hour and a half) or halfway, never right at the start or the end.
- **Change** (`⇧X`) lists up to five others. Their times are estimates until you pick one. **Earlier** and **Later** (`,` `.`) look elsewhere on the route.
- **While the car charges:** when [your electric car](#your-electric-car) stops to charge on the way, a place within a short walk of the charger comes first ("Charging 25 min at …, restaurant 200 m away"). It goes on the route with that stop: no stop more, and no extra time.
- *Charging* opens the [charging stops](#charging-stops) proposed when the charge isn't enough. Otherwise, or without a car, it suggests a fast charger (Finland only), where your car is charged to 80 %.
- Many places have no opening hours in OpenStreetMap: those are suggested too, as *Opening hours unknown*. On a holiday the hours may differ.
- It looks only around a few towns and junctions near the right part of the route, not the whole way, so a good place in between can be missed.
- [Companion](../../docs/companion.md#more-views) has them on your phone too, worked out by this computer.
- `maps suggest food FROM TO` (`cafe`, `charge`) does the same in the terminal: `--around MINUTES` from the start, `--via STOP`, `--mode`, `--charge PERCENT`, `--json`.

## Your electric car

⌘, then `y`: search the make and model, pick the version, and its numbers fill in: usable battery, consumption, plug, and the greatest DC and AC power. Each can be changed, and a car not in the list is written by hand. It is the same on all your computers.

A route by car then tells the charge left at each stop and at the end, from the charge at the start set in *Charging* (80 % at first, then as you left it). Below the least you want left (10 % at first) it is orange; when there isn't enough, a red battery shows it on the route and at the places (its tip: how far the charge lasts), and the steps where it runs out.

- **It is an estimate.** In it are the distance, your car's consumption, and speed: over 90 km/h the drag of the air adds to it, by a typical car (100 km/h a tenth more, 120 a third). Not in it: the weather, hills, wind or load. A ferry takes nothing.
- **Winter** adds a percentage you choose (25 % at first) while the snowflake, `⇧W`, is on. It doesn't follow the temperature.
- **Consumption** from the list is the usable battery over WLTP's range. WLTP's own kWh/100 km is higher, as it counts charging losses. On the road most cars take more than either: your car's own average is the best number to put there.
- The list has cars sold in Finland and comes with Maps ([`lib/cars.json`](lib/cars.json)), so nobody learns which one you pick. The figures are the makers' own published ones where we found them, else Wikipedia's; each car has its source. Few makers tell the usable battery, so it often has a source of its own, and where none said which it was, the panel tells. There is no open database with a licence that would do: a car that is missing or wrong is a line in that file.

### Charging stops

When the charge isn't enough, Maps proposes where to charge: the route tells the whole time with the stops, and *Charging* under it how many and how long, and once opened each charger with its power, the charge on coming and leaving and the minutes there. The chargers are on the map. `⇧N` or *Add stops* adds them all, with Undo; the route never changes by itself. Finland only.

A click on one, on the map or in the sidebar, opens it in its place: how many are free now, the charge on arrival and on leaving, and the minutes there (ⓘ: its card, with plugs, prices and opening hours).

- **Accept** (`n`) adds that stop alone. The others stay proposed, and are worked out again with it.
- **Change** (`⇧X`) lists up to five other chargers that suit your car and get you there, the quickest trip first, with how much longer it takes. The one you pick takes the stop's place in the proposal, the others stay if they can, and nothing is added yet. The times in the list are estimates made on this computer; only the one picked is asked of the route service.
- A stop on the route has **Change** and **Remove** (`d`) there.

- They are the stops with which driving and charging together take the least time. Each keeps at least 10 % left on coming to a charger and on arrival; both are set with your car's numbers.
- **The times are estimates.** Charging is counted at the charger's or your car's greatest power, whichever is less: the car's in full up to 50 % of charge, falling to half of it by 80 % and to a quarter and less after that. Each stop has 5 minutes more to leave the road and plug in. Without your car's power it is guessed from the battery (1.5 kW for each kWh).
- Only chargers with your car's plug, within 2 km of the route: at least 20 kW, or 11 kW for a car that only takes AC. One known to be out of order is left out. One taken now may be proposed, as that says little about when you get there: its colour and words tell.
- When no chargers get you there, a route would need more than eight stops, or a part of it is where the chargers aren't known, Maps says so (and which part) and proposes none.
- An added stop keeps the charge it is left with. If the route changes so that it isn't enough any more, *Update charging* gives the new ones.
- `maps route` tells them too (`plan` in `--json`).

## Charging points

`e`, or the charger button, shows where an electric car can be charged. **Finland only** for now; the map says so when all of it is elsewhere.

- Near, a mark tells a site's greatest power (`22 kW`), that of the free ones when there are any, and under it how many are free of all (`2/4`). Its colour tells the state: green, some are free; yellow, all are taken now; red, out of order; grey, it isn't known (`?/4`). The card says it in words. Where marks are close together one tells its power alone, or is a dot until you go nearer. Far out, a ring tells how many sites are there: click it to go nearer.
- The picked one has a ring in your theme's colour and is always whole, from far out and when the filter leaves it out too.
- `⇧P` changes the minimum power (any, 50, 150 kW) and `⇧C` the plug type (any, CCS, Type 2, CHAdeMO). The marks then count only what fits.
- A mark's card has each operator's plugs, how many are free and when that last changed, the price now, and the opening times. `⇧R` goes there, `f` saves it.
- On a route by car, with [your electric car](#your-electric-car) given, *All chargers on the way* in the sidebar's *Charging* (`e`) lists those within 2 km of the route in driving order, with how far on they are: those of 50 kW or more, unless you picked a power. The map then shows those alone, and once it is closed what it showed before. The charger button on the map, while lit, takes them all away.
- Those your car can't plug into are left out along a route, and its plug is marked among the choices. Where to stop, and for how long, is in [Charging stops](#charging-stops).
- What isn't told is shown as unknown. About a quarter of the plugs come without a price, and an operator that has sent nothing for a day counts as unknown. Prices are in the country's own money and have VAT in them unless the card says otherwise, and may differ in the operator's own app; a list's *+ fees* means the card has more to pay from the start.
- `maps chargers` lists those near where Maps was left, or `--near LAT,LNG`; `--route FROM TO [--via STOP]…` those along the route. `--power KW`, `--connector ccs|type2|chademo`, `--limit N`, and `--json` for scripts.

The places and prices are read once a day, the free ones each minute while they show (every five when you are in another window).

### Adding a source of charging points

A country's is one file in [`lib/`](lib), and its name in `SOURCES` in [`lib/chargesources.py`](lib/chargesources.py). The map, a card, the lists, a route's [charging stops](#charging-stops), the terminal and Claude know only what `chargesources.py` makes of it, so nothing else changes; a route over a border uses each country's. [`lib/testcharge.py`](lib/testcharge.py) is the shortest there can be (the tests' made-up country), [`lib/fintraffic.py`](lib/fintraffic.py) a real one. It has:

- `ID` (the file's name), `NAME`, `CREDIT` and `KEY`, as [a traffic source](#adding-a-traffic-source) has them.
- `AREA`: `{"name", "outline", "cc", "zone"}`, from `lib/areas.py`: the country's code in small letters and its time zone are for the opening hours and the prices of the day.
- `places()`: `(stations, tariffs)`, the whole area at once, asked once a day, so the service doesn't learn where you look. One asked by a part of the map isn't supported yet.
  - A station is `{"lat", "lng", "points"}`, and where it tells them `name`, `operator`, `website`, `phone`, `street`, `postcode`, `city` and `hours` (as OpenStreetMap writes them). `points` is `[[id, [[plug, kW, [ids of its tariffs]], …]], …]`, `plug` one of `WORDS`, any other becomes `other`. Stations within 60 m are made one mark. One more than half a degree outside the area is left out as a slip.
  - `tariffs` is `{id: tariff}`, a tariff OCPI's: `currency` (three letters; without it the price is shown as unknown), `elements`, and `taxIncluded` (`"NO"` when it isn't), `type`, `minPrice`, `start` and `end` (seconds since 1970) where there are any. A plain price by the kWh is `{"currency": "SEK", "elements": [{"priceComponents": [{"type": "ENERGY", "price": 4.2}]}]}`. None: `{}`.
- `STATES`: how many seconds old the states may be, or 0 when it has none: they are shown as unknown. With them it also has:
  - `states(last, own)`: `({point's id: [state, when it last changed]}, own)`, the state `f` free, `t` taken, `x` out of order or `?`. It is given what it returned the last time (`{}` and `None` at first), for a service that tells only what has changed.
  - `feed(point)`: whose feed a point is in. One with nothing new in a day is dead, and its states unknown.

When the service fails it raises `fetch.Error` with why, in words for the user: the other sources go on, and only a route through its area gets no plan. Send it nothing of the user, add it to *What it sends* above and the credit below, and a test beside `lib/chargesources_test.py`. Companion asks Fintraffic from the phone itself (`config/companion/web/mapsafir.js`), so a new country doesn't show there without a part of its own.

## Accidents and road works

Diamonds on the map, each with the stretch of road it is on: red for accidents and closed roads, orange for road works, grey for other notices. **Finland only** for now. `⇧T` or the cone button hides and shows them.

- A click tells what it is, where, since when and until when, as far as the road authority has told. Its own words are in Finnish. Road works show once you zoom in to a region, accidents and closed roads from further out.
- **On a route by car** those on your way have a row under the routes, which opens to list them, accidents first, with how far on they are. One on a road you only cross, or on one beside yours, isn't listed. The route and its time stay as they are: going around is your choice.
- Outside Finland nothing changes, and a route says when only a part of it is covered. When the service doesn't answer, Maps says so once and shows what it last had for up to half an hour (road works for an hour).
- `maps traffic` lists those near where Maps was left, or `--near LAT,LNG`; `--route FROM TO [--via STOP]…` those on the way. `--limit N`, and `--json` for scripts.

Accidents are asked for every two minutes at most, road works every 15 minutes, and only while Maps is open or you ask.

### Adding a traffic source

A country's road authority is one file in [`lib/`](lib), and its name in `SOURCES` in [`lib/traffic.py`](lib/traffic.py). The map, a route's list, Companion, the terminal and Claude know only what `traffic.py` makes of it, so nothing else changes. [`lib/testland.py`](lib/testland.py) is the shortest there can be (the tests' made-up country), [`lib/digitraffic.py`](lib/digitraffic.py) a real one. It has:

- `ID` (the file's name), `NAME`, and `AREA`: `{"name", "outline"}`, the country's name in words and its border as `(lng, lat)` points. A country's outline goes in `lib/areas.py`, for what else knows the same country.
- `CREDIT`: `{"text", "url", "licence", "licence_url"}`, shown behind the map's © button and with each one opened, as the licence asks. One whose licence wants it always in sight needs a place of its own on the map.
- `FEEDS`: `{name: seconds}`, what it is asked for and how often at most. The answers are kept on the disk, for whoever asks.
- `WHOLE`: whether a feed is the whole area at once. If not, `read` gets a box, always in whole degrees, so the service doesn't learn where you look.
- `KEY`: "" when it needs none. No source with one is in yet; its key would be the user's own, in the keyring.
- `read(feed, box)`: a list of `{"id", "kind", "title", "details", "language", "start", "end", "severity", "link", "geometry"}`. `kind` is one of [`lib/traffic.json`](lib/traffic.json)'s, any other becomes `other`; `start` and `end` are seconds since 1970; `severity` is `low`, `medium` or `high`; `geometry` is GeoJSON's point or line. Only `id` and `geometry` are a must. When the service fails it raises `fetch.Error` with why, in words for the user: the other sources go on.

Send the service nothing of the user (`fetch.py` has the agent's name), add what is sent to *What it sends* above and the credit below, and a test beside `lib/traffic_test.py` with an answer of the service's own, shortened.

## Installing

Launcher › System › Install › Plugins › Maps. It installs `qt6-qtwebengine` (about 270 MB), which draws the map, and `geoclue2`, and needs Nightdrive's Quickshell 0.3.2-4 or newer (`nightdrive update`).

The © button folds the credits as [OpenStreetMap's guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) allow.

The map is drawn by [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), which comes with it. Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap on the OpenMapTiles schema, search by Photon and Nominatim, routes by [Valhalla](https://github.com/valhalla/valhalla) on FOSSGIS's server. Charging points: Fintraffic / [digitraffic.fi](https://www.digitraffic.fi/en/road-traffic/afir/), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), rearranged by Maps (stations of one place as one, VAT added to prices). Accidents and road works: Fintraffic / [digitraffic.fi](https://www.digitraffic.fi/en/road-traffic/), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), rearranged by Maps (shortened, only what holds now, and which are on your route worked out here). A road that is wrong anyone can [fix](https://www.openstreetmap.org/fixthemap).

Needs: qt6-qtwebengine, geoclue2 (installed with it), Quickshell 0.3.2-4 or newer
Keys: Hyper O
