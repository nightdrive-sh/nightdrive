#!/usr/bin/env python3
"""A made-up home for the README's and the website's pictures of the apps (#5124): one person's week in Mail, Calendar,
Tasks, Notes and Files (and Tasks' Project Manager and a run on another computer: demo_claude.py; Reader's feeds and Inbox's messages: demo_apps.py; Viewer's PDF: demo_viewer.py; Logs' sources: demo_logs.py; Forge's prints: demo_forge.py), nothing of anyone's, dated from today so a picture taken any day looks current.

    demo-home.py HOME [--disk]   builds it (--disk: and ~900 MB of big files for Disk Usage); then e.g. `nightdrive testwin --fill HOME -- qs -p plugins/mail/app`

The person is Alex Rivera (alex@example.com); every address is example.com/.org/.net, the mail account's server a
closed port of this computer and the calendars' too, so nothing an app does there reaches anyone. The calendar's
layout (folders, colours, the closed CalDAV account) is the one plugins/calendar/lib/chat_fixture.py writes.
"""

import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "plugins/calendar/lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chat_fixture as cal  # noqa: E402
import demo_apps  # noqa: E402
import demo_claude  # noqa: E402
import demo_forge  # noqa: E402
import demo_logs  # noqa: E402
import demo_viewer  # noqa: E402

ME, ADDRESS = "Alex Rivera", "alex@example.com"
TZ = "+0200"


# --- Calendar -------------------------------------------------------------------------------------------------------

def calendar(home, today):
    folders = cal.build(home, today)
    # chat_fixture's week is for Claude's tests (an invitation that steers Claude among them): ours replaces it
    for f in folders.values():
        for old in f.glob("*.ics"):
            old.unlink()
    m = cal.monday(today)
    day = lambda n: m + dt.timedelta(days=n)  # noqa: E731
    ev, H, W, F = cal.event, folders["Home"], folders["Work"], folders["Family"]
    ev(W, "standup", day(0), "09:00", "09:15", "Stand-up", "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR\r\n")
    ev(W, "planning", day(0), "10:30", "12:00", "Sprint planning", "LOCATION:Room 4\r\n")
    ev(W, "lunch-anna", day(1), "12:00", "13:00", "Lunch with Anna", "LOCATION:Café Aalto\r\n")
    ev(W, "design", day(1), "14:00", "15:30", "Design review", "LOCATION:Room 2\r\n")
    ev(H, "dentist", day(2), "08:00", "08:45", "Dentist", "LOCATION:Main Street 12\r\n")
    people = "".join(f"ATTENDEE;CN={n}:mailto:{n.lower()}@example.com\r\n" for n in ("Aino", "Mikko", "Lena"))
    ev(W, "review", day(2), "13:00", "14:30", "Project review", "ORGANIZER:mailto:sam@example.com\r\n" + people)
    ev(W, "one-one", day(3), "11:00", "11:30", "1:1 with Sam")
    ev(W, "demo", day(3), "15:00", "16:00", "Client demo", "LOCATION:Video call\r\n")
    ev(W, "retro", day(4), "13:00", "14:00", "Retrospective")
    ev(F, "swim", day(1), "17:30", "18:30", "Swimming class")
    ev(F, "choir", day(3), "18:00", "19:30", "Choir practice", "LOCATION:Town hall\r\n")
    ev(H, "run1", day(0), "18:00", "19:00", "Running club")
    ev(H, "run2", day(2), "18:00", "19:00", "Running club")
    ev(H, "sauna", day(5), "17:00", "19:00", "Sauna evening", "LOCATION:Lake cabin\r\n")
    ev(F, "market", day(6), "10:00", "12:00", "Christmas market")
    ev(folders["Holidays"], "release", day(4), None, None, "Release day")
    ev(F, "birthday", day(5), None, None, "Grandma's birthday")


# --- Tasks ----------------------------------------------------------------------------------------------------------

LISTS = {   # id: (name, icon, colour)
    "home": ("Home", "house", "#9ece6a"),
    "work": ("Work", "briefcase", "#7aa2f7"),
    "trip": ("Trip to Lisbon", "plane", "#e0af68"),
}
TASKS = [   # list, title, due in days (None: none), extra properties
    ("home", "Book the car's service", 0, ["DESCRIPTION:Winter tyres too\\, before the snow."]),
    ("home", "Pay the electricity bill", 2, []),
    ("home", "Buy coffee", 0, []),
    ("home", "Return the library books", 5, []),
    ("home", "Get the house ready for winter", 1, ["UID:winter"]),
    ("home", "Clean the gutters", None, ["RELATED-TO;RELTYPE=PARENT:winter", "STATUS:COMPLETED"]),
    ("home", "Drain the garden hose", None, ["RELATED-TO;RELTYPE=PARENT:winter"]),
    ("home", "Bring the patio chairs in", None, ["RELATED-TO;RELTYPE=PARENT:winter"]),
    ("work", "Send the slides for Thursday's demo", 0, ["PRIORITY:1"]),
    ("work", "Review Mikko's pull request", 0, []),
    ("work", "Quarterly report: first draft", 3, ["DESCRIPTION:Numbers from Lena's sheet\\, the rest from last quarter's."]),
    ("work", "Book a room for the retrospective", 1, []),
    ("work", "Idea: a team breakfast on Fridays", None, ["CATEGORIES:idea"]),
    ("trip", "Book the flights", -1, []),
    ("trip", "Find a place near Alfama", 4, []),
    ("trip", "Renew the passport", 10, []),
    ("trip", "Ask Anna for restaurant tips", None, []),
]


def tasks(home, today):
    data = home / ".local/share/nightdrive/tasks"
    for lid, (name, icon, colour) in LISTS.items():
        d = data / lid
        d.mkdir(parents=True, exist_ok=True)
        for f, v in (("displayname", name), ("icon", icon), ("color", colour)):
            (d / f).write_text(v + "\n")
    for i, (lid, title, due, extra) in enumerate(TASKS):
        uid = next((e[4:] for e in extra if e.startswith("UID:")), f"demo-{i}")
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nightdrive//Tasks//EN", "BEGIN:VTODO", f"UID:{uid}",
                 "DTSTAMP:20261201T080000Z", f"CREATED:20261201T08{i:02d}00Z", f"SUMMARY:{title}",
                 f"X-NIGHTDRIVE-NUMBER:{101 + i}"]
        if due is not None:
            lines.append("DUE;VALUE=DATE:" + (today + dt.timedelta(days=due)).strftime("%Y%m%d"))
        lines += [e for e in extra if not e.startswith("UID:")]
        if not any(e.startswith("STATUS:") for e in extra):
            lines.append("STATUS:NEEDS-ACTION")
        lines += ["END:VTODO", "END:VCALENDAR"]
        (data / lid / f"{uid}.ics").write_text("\r\n".join(lines) + "\r\n", newline="")


# --- Mail -----------------------------------------------------------------------------------------------------------

MAILS = [   # folder, from, subject, text, days ago, hour, tags, answers (a subject earlier in the list)
    ("INBOX", "Maya Lindqvist <maya@example.org>", "Cabin weekend",
     "Hi Alex,\n\nWho's in for the cabin on the 9th? I can drive, there's room for three more.\n\nThe sauna is "
     "fixed, and the lake should be frozen by then.\n\nMaya", 3, 9, "", ""),
    ("INBOX", "Sam Okafor <sam@example.org>", "Re: Cabin weekend",
     "Count me in, and I can drive too. I'll bring the board games.\n\nSam", 2, 14, "", "Cabin weekend"),
    ("INBOX", "Lena Rivera <lena@example.net>", "Re: Cabin weekend",
     "I'm in too! I'll bring the camping stove and something for the grill.\n\nLena", 0, 8, "unread", "Cabin weekend"),
    ("INBOX", "Priya Natarajan <priya@example.com>", "Recipe you asked for",
     "Here it is: the cardamom buns from Sunday. The trick is to let the dough rest overnight.\n\nPriya", 0, 10,
     "unread", ""),
    ("INBOX", "City Library <noreply@library.example.org>", "Your books are due on Monday",
     "Two loans are due on Monday. Renew them online or return them at any branch.", 0, 7, "unread", ""),
    ("INBOX", "Mikko Virtanen <mikko@example.com>", "Slides for Thursday",
     "Hi,\n\nCould you send the slides for Thursday's demo by tomorrow? I'll put the agenda together.\n\nMikko",
     1, 16, "flagged", ""),
    ("INBOX", "Aino Korhonen <aino@example.com>", "Design review notes",
     "Thanks for today! Notes from the review are in the shared folder, with the three changes we agreed on.\n\nAino",
     1, 15, "", ""),
    ("INBOX", "Northwind Air <bookings@air.example.net>", "Your trip to Lisbon",
     "Your booking is confirmed. Check-in opens 24 hours before departure.", 2, 11, "", ""),
    ("INBOX", "Tom Berg <tom@example.org>", "Running club on Wednesday",
     "We'll do the lake loop this week, 8 km at an easy pace. Meet at the bridge at six.\n\nTom", 3, 19, "", ""),
    ("INBOX", "Anna Holm <anna@example.net>", "Lisbon tips",
     "You'll love it! Take tram 28 early in the morning, and have dinner in Alfama. List attached soon.\n\nAnna",
     4, 20, "", ""),
    ("INBOX", "Oak & Pine <hello@oakpine.example.com>", "Your order has shipped",
     "Your order is on its way and should arrive by Friday.", 5, 12, "", ""),
    ("Sent", f"{ME} <{ADDRESS}>", "Re: Cabin weekend",
     "Count me in! I'll bring the sausages.\n\nAlex", 2, 18, "", "Cabin weekend"),
]


def mail(home, today):
    root, conf = home / "Mail", home / ".config/nightmail"
    conf.mkdir(parents=True, exist_ok=True)
    for f in ("INBOX", "Sent", "Drafts", "Archive", "Spam", "Trash", "Receipts"):
        for sub in ("cur", "new", "tmp"):
            (root / "alex" / f / sub).mkdir(parents=True, exist_ok=True)
    (conf / "account.conf").write_text(
        f"[account alex]\nname = {ME}\naddress = {ADDRESS}\nsmtp = localhost:1\nsent = alex/Sent\n"
        "drafts = alex/Drafts\nsignature = Alex\n")
    # A relative path is from HOME, so the database still works in testwin's copy of this home
    (home / ".notmuch-config").write_text(
        f"[database]\npath=Mail\n[user]\nname={ME}\nprimary_email={ADDRESS}\n"
        "[new]\ntags=inbox;\n[search]\nexclude_tags=deleted;spam;\n")
    env = dict(os.environ, HOME=str(home), NOTMUCH_CONFIG=str(home / ".notmuch-config"))
    notmuch = lambda *a, data=None: subprocess.run(["notmuch", *a], env=env, input=data, text=True,  # noqa: E731
                                                   capture_output=True, check=True)
    notmuch("new", "--quiet")
    ids = {}
    for i, (folder, who, subject, text, ago, hour, tags, answers) in enumerate(MAILS):
        when = dt.datetime.combine(today - dt.timedelta(days=ago), dt.time(hour, 5 * i % 60))
        mid = f"demo-{i}@example.com"
        ids.setdefault(subject, mid)
        back = f"In-Reply-To: <{ids[answers]}>\nReferences: <{ids[answers]}>\n" if answers else ""
        to = ADDRESS if folder != "Sent" else "Maya Lindqvist <maya@example.org>"
        msg = (f"From: {who}\nTo: {to}\nSubject: {subject}\nMessage-ID: <{mid}>\n"
               f"Date: {when.strftime('%a, %d %b %Y %H:%M:%S')} {TZ}\n{back}MIME-Version: 1.0\n"
               f"Content-Type: text/plain; charset=utf-8\n\n{text}\n")
        flags = [] if folder == "INBOX" else ["-inbox"]
        notmuch("insert", f"--folder=alex/{folder}", *flags, *(f"+{t}" for t in tags.split()), data=msg)


# --- Notes and Files ------------------------------------------------------------------------------------------------

NOTES = {
    "Lisbon.md": "# Lisbon\n\n- Tram 28 early, before the crowds\n- Dinner in Alfama: ask Anna\n- Belém on Sunday "
                 "#travel\n",
    "Work/Retro ideas.md": "# Retro ideas\n\n1. What went well\n2. What didn't\n3. One thing to try next sprint\n\n"
                           "#work\n",
    "Work/Demo outline.md": "# Demo outline\n\n- The new search\n- Offline mode\n- Questions\n\n#work\n",
    "Recipes/Cardamom buns.md": "# Cardamom buns\n\nLet the dough rest overnight. 200 °C, 12 minutes.\n\n#recipes\n",
    "Books to read.md": "# Books to read\n\n- [ ] The Overstory\n- [x] Piranesi\n- [ ] A Psalm for the Wild-Built\n",
    "Groceries.md": "# Groceries\n\n- [ ] Coffee\n- [ ] Oat milk\n- [x] Rye bread\n- [ ] Eggs\n",
}
FILES = {
    "Documents/Quarterly report draft.md": "# Q4 report\n\nDraft.\n",
    "Documents/Lease agreement.pdf": "%PDF-1.4\n% made-up\n",
    # Text's picture opens these two (#5595), so they are long enough to fill its window
    "Documents/Budget 2027.csv": "month,rent,food,transport,savings\n" + "".join(
        f"{m},950,{f},{t},{v}\n" for m, f, t, v in [
            ("January", 410, 62, 300), ("February", 385, 62, 300), ("March", 420, 75, 250), ("April", 398, 62, 300),
            ("May", 445, 90, 200), ("June", 470, 120, 150), ("July", 520, 140, 100), ("August", 430, 62, 300),
            ("September", 405, 62, 300), ("October", 415, 62, 300), ("November", 400, 62, 350),
            ("December", 560, 95, 150)]),
    "Documents/Cabin packing list.txt": (
        "Cabin weekend, 9-11 January\n\nTo bring\n- Sleeping bag and a liner\n- Headlamp, spare batteries\n"
        "- Wool socks, two pairs\n- Camping stove and a gas can\n- Matches in a jar\n- Coffee, oat milk, rye bread\n"
        "- Board games (the short ones)\n\nAsk Lena\n- Sauna wood: enough for two evenings?\n- The key: under the "
        "blue pot\n\nLeave by four on Friday to beat the traffic.\n"),
    "Downloads/Boarding-pass.pdf": "%PDF-1.4\n% made-up\n",
    "Downloads/receipt-oak-pine.pdf": "%PDF-1.4\n% made-up\n",
    "Projects/website/index.html": "<!doctype html><title>Hello</title>\n",
    "Projects/website/README.md": "# website\n",
    "Projects/website/deploy.sh": (
        "#!/usr/bin/env bash\n# Builds the site and copies it to the server. Run from the project's folder:\n"
        "#   ./deploy.sh            to the staging site\n#   ./deploy.sh --live     to www.example.com\n"
        "set -euo pipefail\n\nSTAGING=deploy@staging.example.com:/srv/www\nLIVE=deploy@www.example.com:/srv/www\n"
        "OUT=build\n\ntarget=$STAGING\n[[ ${1:-} == --live ]] && target=$LIVE\n\n"
        "echo \"Building into $OUT…\"\nrm -rf \"$OUT\"\nmkdir -p \"$OUT\"\ncp index.html \"$OUT/\"\n"
        "cp -r assets \"$OUT/\" 2>/dev/null || true\n\n"
        "# Pictures over 400 KB slow the first page down: say which, but don't stop\n"
        "find \"$OUT\" -name '*.jpg' -size +400k -printf 'large: %p (%k KB)\\n'\n\n"
        "echo \"Copying to $target…\"\nrsync -az --delete \"$OUT/\" \"$target/\"\n"
        "echo \"Done: $(date '+%H:%M')\"\n"),
    "Music/.keep": "",
}


def notes_and_files(home):
    for name, text in {**{f"Notes/{k}": v for k, v in NOTES.items()}, **FILES}.items():
        p = home / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    # Pictures: crops of the repo's own wallpapers, so the grid has something to show
    pics = home / "Pictures"
    pics.mkdir(exist_ok=True)
    if shutil.which("magick"):
        # (wallpaper, crop, hue): where each has its light, some turned a little in hue so the tiles aren't alike
        crops = [("nightdrive", "1500x1000+1800+0", 100), ("night-waves", "1500x1000+1700+400", 100),
                 ("nightdrive", "1500x1000+600+500", 85), ("night-waves", "1500x1000+0+500", 115),
                 ("nightdrive", "1500x1000+1200+200", 120), ("night-waves", "1500x1000+900+300", 90),
                 ("nightdrive", "1500x1000+1840+400", 75), ("night-waves", "1500x1000+1200+700", 130)]
        for i, (wall, geo, hue) in enumerate(crops):
            subprocess.run(["magick", str(REPO / f"wallpapers/{wall}.jpg"), "-crop", geo, "+repage",
                            "-modulate", f"100,100,{hue}", "-resize", "1200x", str(pics / f"IMG_04{12 + i}.jpg")],
                           check=True)


PEOPLE = [  # name, organisation, email, phone, city, birthday
    ("Maya Lindqvist", "", "maya@example.org", "+358 40 555 0101", "Turku", "1990-03-14"),
    ("Sam Okafor", "Northwind", "sam@example.org", "+358 40 555 0102", "Helsinki", ""),
    ("Lena Rivera", "", "lena@example.net", "+358 40 555 0103", "Espoo", "1993-12-21"),
    ("Priya Natarajan", "Oak & Pine", "priya@example.com", "+358 40 555 0104", "Helsinki", ""),
    ("Mikko Virtanen", "Northwind", "mikko@example.com", "+358 40 555 0105", "Tampere", "1987-06-02"),
    ("Aino Korhonen", "Northwind", "aino@example.com", "+358 40 555 0106", "Helsinki", ""),
    ("Tom Berg", "Running club", "tom@example.org", "+358 40 555 0107", "Vantaa", ""),
    ("Anna Holm", "", "anna@example.net", "+351 21 555 0108", "Lisbon", "1991-09-30"),
    ("Chloé Martin", "Studio Martin", "chloe@example.com", "+33 1 55 50 0109", "Lyon", ""),
    ("David Kim", "", "david@example.org", "+358 40 555 0110", "Oulu", ""),
    ("Elif Demir", "Northwind", "elif@example.com", "+358 40 555 0111", "Helsinki", ""),
    ("Grace Liu", "", "grace@example.net", "+358 40 555 0112", "Espoo", ""),
]


def contacts(home):
    """Contacts' cards, as vdirsyncer leaves them: one folder per account and address book, a .vcf per person; the
    account's server a closed port, so a sync fails at once"""
    conf = home / ".config/contacts"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "accounts.conf").write_text(f"[account icloud]\ntype = icloud\naddress = {ADDRESS}\n"
                                        "password-cmd = echo unused\n")
    d = home / ".local/share/contacts/icloud/card"
    d.mkdir(parents=True, exist_ok=True)
    for i, (name, org, mail, phone, city, born) in enumerate(PEOPLE):
        first, last = name.split(" ", 1)
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"UID:demo-{i}", f"FN:{name}", f"N:{last};{first};;;",
                 f"EMAIL;TYPE=HOME:{mail}", f"TEL;TYPE=CELL:{phone}", f"ADR;TYPE=HOME:;;;{city};;;"]
        lines += [f"ORG:{org}"] if org else []
        lines += [f"BDAY:{born}"] if born else []
        lines.append("END:VCARD")
        (d / f"demo-{i}.vcf").write_text("\r\n".join(lines) + "\r\n", newline="")


RECORDINGS = {  # name: (seconds, transcript or "")
    "Team retro notes": (252, "[00:00] Okay, the retro. What went well: the new search shipped on time, and the demo "
                              "went smoothly.\n\n[01:10] What didn't: the review queue grew again. Mikko suggests "
                              "smaller pull requests, at most a day's work each.\n\n[02:35] One thing to try: a short "
                              "check-in on Wednesdays instead of the long Friday meeting.\n"),
    "Idea for the cabin trip": (95, "[00:00] Note to self: bring the camping stove, and ask Lena about the sauna "
                                    "wood. Leave by four to beat the traffic.\n"),
    "Choir warm-up": (48, ""),
}


def recordings(home):
    """Recorder's list: silent WAVs at 8 kHz, so a few minutes take a few MB, each with its transcript beside it"""
    import wave
    d = home / "Recordings"
    d.mkdir(exist_ok=True)
    for name, (secs, text) in RECORDINGS.items():
        with wave.open(str(d / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\0\0" * 8000 * secs)
        if text:
            (d / f"{name}.txt").write_text(text)


BIG = {     # Disk Usage's picture (--disk): MB each, allocated, never written; under testwin's 1 GB for a --fill
    "Videos/Lake cabin 2025.mp4": 260, "Videos/Choir concert.mp4": 170, "Projects/website/node_modules/.pack": 120,
    "Music/Library/albums.db": 90, "Downloads/Fedora-Workstation-44.iso": 140, "Documents/Scans.zip": 60,
    ".cache/thumbnails/large.db": 70,
}


def disk(home):
    """Large files for Disk Usage, which counts allocated blocks: fallocate gives them without writing a byte"""
    for name, mb in BIG.items():
        p = home / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as f:
            os.posix_fallocate(f.fileno(), 0, mb << 20)


def build(home, today=None):
    home, today = Path(home), today or dt.date.today()
    home.mkdir(parents=True, exist_ok=True)
    calendar(home, today)
    tasks(home, today)
    demo_claude.tasks(home, today)
    mail(home, today)
    notes_and_files(home)
    recordings(home)
    contacts(home)
    demo_apps.reader(home)
    demo_apps.inbox(home)
    demo_viewer.viewer(home)
    demo_logs.logs(home)
    demo_forge.build(home, today)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--disk"]):
        sys.exit(__doc__)
    build(sys.argv[1])
    if "--disk" in sys.argv:
        disk(Path(sys.argv[1]))
    print(sys.argv[1])
