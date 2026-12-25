"""What a place of OpenStreetMap is in words: its kind and icon from its main tag, its address from the parts Photon and
Nominatim give. Both services' places come out of here alike (place())."""
import re

# Where the house number comes before the street, and the postcode after the city
NUMBER_FIRST = {"us", "gb", "ie", "ca", "au", "nz", "fr", "in", "za", "lu", "mc", "il", "th", "my", "sg", "ph", "hk"}

KINDS = {
    ("place", "house"): "Address", ("building", "yes"): "Building", ("highway", "bus_stop"): "Bus stop",
    ("highway", "motorway"): "Motorway", ("highway", "pedestrian"): "Pedestrian street", ("highway", "footway"): "Footpath",
    ("highway", "path"): "Path", ("highway", "cycleway"): "Cycleway", ("highway", "track"): "Track",
    ("highway", "steps"): "Steps", ("highway", "platform"): "Platform", ("amenity", "cafe"): "Café", ("amenity", "atm"): "Cash machine", ("amenity", "fuel"): "Petrol station",
    ("amenity", "pub"): "Pub", ("amenity", "place_of_worship"): "Place of worship", ("tourism", "attraction"): "Attraction",
    ("tourism", "alpine_hut"): "Mountain hut", ("shop", "yes"): "Shop", ("shop", "convenience"): "Convenience store",
    ("shop", "department_store"): "Department store", ("shop", "doityourself"): "Hardware store", ("shop", "mall"): "Shopping centre",
    ("shop", "car_repair"): "Car repair", ("office", "government"): "Government office", ("office", "yes"): "Office",
    ("leisure", "fitness_centre"): "Gym", ("natural", "water"): "Lake", ("aeroway", "aerodrome"): "Airport",
}
# Kinds that favourites and recents were saved with, in today's words (app/Lookup.qml has the same for recents)
OLD_KINDS = {"Place": "", "Place on the map": "Dropped pin", "Sight": "Attraction"}
# Shops whose own word says it; the rest get "shop" after theirs (Clothes shop)
SHOPS = {"supermarket", "bakery", "butcher", "hairdresser", "kiosk", "florist", "greengrocer", "laundry", "optician",
         "travel_agency", "pharmacy", "confectionery", "tailor"}
GLYPHS = {
    "restaurant": "utensils", "fast_food": "utensils", "food_court": "utensils", "cafe": "coffee", "bar": "beer", "pub": "beer",
    "hotel": "bed", "hostel": "bed", "motel": "bed", "guest_house": "bed", "apartment": "bed", "museum": "landmark",
    "school": "school", "university": "graduation-cap", "college": "graduation-cap", "library": "library",
    "hospital": "hospital", "clinic": "hospital", "doctors": "hospital", "dentist": "hospital", "pharmacy": "pill",
    "bank": "banknote", "atm": "banknote", "place_of_worship": "church", "cinema": "film", "fuel": "fuel",
    "parking": "circle-parking", "bus_station": "bus", "bus_stop": "bus", "ferry_terminal": "ship", "bicycle_rental": "bike",
    "tram_stop": "tram-front", "aerodrome": "plane", "park": "trees", "garden": "trees", "wood": "trees", "peak": "mountain",
    "water": "waves", "beach": "waves", "bay": "waves", "fitness_centre": "dumbbell", "sports_centre": "dumbbell",
    "house": "house", "attraction": "landmark", "castle": "landmark", "monument": "landmark",
}
KEY_GLYPHS = {"shop": "shopping-bag", "railway": "train-front", "highway": "route", "building": "building", "office": "building",
              "waterway": "waves", "historic": "landmark", "place": "map", "boundary": "map", "aeroway": "plane"}
# How close to look at what gives no extent of its own, by Photon's type and Nominatim's
ZOOMS = {"country": 5, "state": 7, "region": 7, "county": 9, "city": 11, "town": 12.5, "village": 13.5, "district": 13.5,
         "suburb": 13.5, "locality": 14.5, "neighbourhood": 14.5, "street": 15.5, "road": 15.5}


def kind(key, value, tags=None, level=""):
    """The words for a main tag (amenity=bus_station), and level, the service's own word for an area (city, state)."""
    tags = tags or {}
    if key == "railway" and value in ("station", "halt", "stop"):
        return "Metro station" if "subway" in (tags.get("station"), tags.get("subway") and "subway") else "Railway station"
    if (key, value) in KINDS:
        return KINDS[key, value]
    if key == "highway":
        return "Street"
    if key == "boundary" and level:
        value = level
    word = (key if value in ("yes", "") else value).replace("_", " ")
    if key == "shop" and value not in SHOPS:
        word += " shop"
    word = word[:1].upper() + word[1:]
    return OLD_KINDS.get(word, word)        # place=yes says nothing


def glyph(key, value):
    return GLYPHS.get(value) or KEY_GLYPHS.get(key) or "map-pin"


def street(parts):
    s, n = parts.get("street") or "", parts.get("number") or ""
    if not s:
        return ""
    return (f"{n} {s}" if parts.get("cc") in NUMBER_FIRST else f"{s} {n}").strip()


def lines(parts, name=""):
    """An address as on an envelope, without what the name says already."""
    city, code = parts.get("city") or "", parts.get("postcode") or ""
    if city == name:
        city = parts.get("state") or ""
        code = ""
    town = f"{city} {code}" if parts.get("cc") in NUMBER_FIRST else f"{code} {city}"
    out = []
    for line in (street(parts), "" if street(parts) else parts.get("district") or "", town.strip(), parts.get("country") or ""):
        if line and line != name and line not in out:
            out.append(line)
    return out


def brief(parts, name=""):
    """A row's second line: enough to tell two of the same name apart."""
    s, city = street(parts), parts.get("city") or ""
    want = [s, city] if s else [parts.get("district") or "", city, parts.get("state") or "" if not city or city == name else "",
                                parts.get("country") or ""]
    out = []
    for w in want:
        if w and w != name and w not in out:
            out.append(w)
    return ", ".join(out)


def place(osm_type, osm_id, key, value, name, parts, lat, lng, level="", tags=None, box=None):
    """A place as Maps has it everywhere: the window, recents and --json. box is [west, south, east, north]."""
    title = name or street(parts) or parts.get("district") or parts.get("city") or parts.get("country") or f"{lat:.5f}, {lng:.5f}"
    unnamed = not name and bool(street(parts))
    words = "Address" if unnamed and parts.get("number") and value in ("yes", "house", "residential", "apartments", "detached", "") \
        else kind(key, value, tags, level)
    return {
        "id": f"{osm_type[:1].upper()}{osm_id}" if osm_type and osm_id else "",
        "name": title, "kind": words, "glyph": glyph(key, value), "lat": lat, "lng": lng,
        "address": lines(parts, title),
        # Whole, to copy, and for a place that is given another name than its address
        "full": lines({**parts, "street": parts.get("street") or (name if key == "highway" else "")}), "brief": brief(parts, title), "cc": parts.get("cc") or "",
        "zoom": ZOOMS.get(level, 16.5), "box": box if level in ZOOMS else None,
    }


def coordinates(text):
    """(lat, lng) of a text that is nothing but them ("60.17, 24.94"), else None."""
    m = re.fullmatch(r"\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*", text)
    if not m or "." not in text:
        return None
    lat, lng = float(m[1]), float(m[2])
    return (lat, lng) if abs(lat) <= 90 and abs(lng) <= 180 else None


def spot(lat, lng, name=""):
    """A place that is only a point on the map."""
    at = f"{lat:.5f}, {lng:.5f}"
    return {"id": "", "name": name or at, "kind": "Dropped pin", "glyph": "map-pin", "lat": lat, "lng": lng,
            "address": [at] if name else [], "full": [at], "brief": at if name else "", "cc": "", "zoom": 16, "box": None}
