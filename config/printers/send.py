"""What `nightdrive printers` changes (cli.py): print a file, a test page, cancel jobs, set the default printer.
CUPS's own lp, cancel and lpoptions do it (cups.run); an Office document is turned into a PDF by LibreOffice first.

lp copies the document into CUPS's spool before it returns, so a converted PDF can go as soon as lp is done."""
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile

import choose
import cups
import network
import urf
from cups import CupsError

# CUPS's own test page: a banner that cups-filters' bannertopdf fills in with the printer's name, model and options
TESTPAGE = "/usr/share/cups/data/testprint"
TESTPAGE_PDF = "/usr/share/cups/data/default-testpage.pdf"  # the same page unfilled, if the banner isn't there
CONVERT_TIMEOUT = 180  # seconds LibreOffice may take to turn one document into a PDF
MAX_COPIES = 99        # what printers commonly take (copies-supported 1-99)
SIDES = {"long": "two-sided-long-edge", "short": "two-sided-short-edge", "off": "one-sided"}

# Printed as they are: CUPS's filters (cups-filters) turn these into what the printer takes
DIRECT_TYPES = ("application/pdf", "application/postscript", "image/png", "image/jpeg", "image/tiff", "image/svg+xml",
                "image/x-portable-", "text/")
# Any other picture (GIF, BMP, WebP, HEIC, AVIF…) CUPS has no filter for to paper (cupsfilter --list-filters): ImageMagick,
# which Nightdrive installs, turns it into a PNG first. HEIC and AVIF, which Fedora's ImageMagick doesn't read, GdkPixbuf
# does first: its glycin loaders (Loupe's, in packages.txt) read them in a sandbox, as Files' preview does (#5153).
CONVERT_IMAGE_TIMEOUT = 60  # seconds for one picture
# Their ImageMagick coder, by the name's ending or the MIME type: given to it, so a file whose content is another format
# (an SVG named .gif, which may fetch what it refers to) fails instead of being read as that. By name too: Python may
# not know the newer ones.
IMAGE_EXT = {".gif": "gif", ".bmp": "bmp", ".webp": "webp", ".heic": "heic", ".heif": "heic", ".avif": "avif"}
IMAGE_TYPES = {"image/gif": "gif", "image/bmp": "bmp", "image/x-ms-bmp": "bmp", "image/webp": "webp",
               "image/heic": "heic", "image/heif": "heic", "image/avif": "avif"}
# Through LibreOffice: documents, spreadsheets and presentations, theirs and Microsoft's
OFFICE_EXT = {".odt", ".ods", ".odp", ".odg", ".fodt", ".fods", ".doc", ".docx", ".rtf", ".xls", ".xlsx",
              ".ppt", ".pptx", ".pages", ".numbers", ".key", ".wpd", ".pub", ".vsd", ".vsdx"}
PAGES_RE = re.compile(r"^\d+(-\d*)?(,\d+(-\d*)?)*$")  # 1-3,5,8- as lp -P takes it


def mime_type(path):
    """By the name first, then by the content (file(1)): a .md or a name without an extension is still text."""
    kind = mimetypes.guess_type(path)[0]
    if kind:
        return kind
    try:
        return subprocess.run(["file", "--brief", "--mime-type", path], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def kind(path):
    """"office", "image" (to PNG first), "direct", or None for what can't be printed (an archive, a program)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in OFFICE_EXT:
        return "office"
    if ext in IMAGE_EXT:
        return "image"
    t = mime_type(path) or ""
    if t.startswith("application/vnd.oasis.opendocument") or t.startswith("application/vnd.openxmlformats"):
        return "office"
    if t.startswith(DIRECT_TYPES):
        return "direct"
    return "image" if t in IMAGE_TYPES else None


def coder(path):
    """ImageMagick's coder for a picture kind() calls "image"."""
    return IMAGE_EXT.get(os.path.splitext(path)[1].lower()) or IMAGE_TYPES.get(mime_type(path) or "")


def libreoffice():
    for name in ("soffice", "libreoffice"):
        if shutil.which(name):
            return name
    return None


def to_pdf(path, outdir):
    """The document as a PDF in outdir, made by LibreOffice without a window. A profile of its own: with the user's
    LibreOffice open, a second soffice on the same profile hands the job to it and may never return."""
    office = libreoffice()
    if not office:
        raise CupsError(f"Printing {os.path.basename(path)} needs LibreOffice to turn it into a PDF, and it isn't "
                        "installed (nightdrive software search libreoffice). PDFs, images and text print without it.")
    profile = os.path.join(outdir, "profile")
    args = [office, f"-env:UserInstallation=file://{profile}", "--headless", "--norestore",
            "--convert-to", "pdf", "--outdir", outdir, path]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=CONVERT_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise CupsError(f"LibreOffice didn't turn {os.path.basename(path)} into a PDF in {CONVERT_TIMEOUT} s")
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    if not os.path.isfile(pdf):
        lines = [ln for ln in (r.stderr or r.stdout).splitlines() if ln.strip()]
        raise CupsError(f"LibreOffice couldn't turn {os.path.basename(path)} into a PDF"
                        + (f": {lines[-1].strip()}" if lines else ""))
    return pdf


PIXBUF_CODERS = ("heic", "avif")   # read by GdkPixbuf before ImageMagick: its format names are the same


def pixbuf_png(path, outdir, kind):
    """A HEIC or AVIF as a PNG in outdir, turned as it is shown, by GdkPixbuf; None when it can't, or when its content
    is another format than its name says (glycin tells by the content: an SVG named .heic isn't read as an SVG)."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        fmt, _, _ = GdkPixbuf.Pixbuf.get_file_info(path)
        if not fmt or fmt.get_name() != kind:
            return None
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
        pb = pb.apply_embedded_orientation() or pb
        png = os.path.join(outdir, "print.png")
        pb.savev(png, "png", [], [])
        return png
    except Exception:
        return None


def to_png(path, outdir, magick_coder=None):
    """The picture as a PNG in outdir, by ImageMagick: its first frame (a GIF's), turned as its camera says (a HEIC's).
    magick_coder: ImageMagick's coder when it isn't coder(path)'s (an SVG for a URF-only printer)."""
    if not magick_coder and coder(path) in PIXBUF_CODERS:
        png = pixbuf_png(path, outdir, coder(path))
        if png:
            return png
    if not shutil.which("magick"):
        raise CupsError(f"Printing {os.path.basename(path)} needs ImageMagick to turn it into a PNG, and it isn't "
                        "installed (sudo dnf install ImageMagick). PNG, JPEG, TIFF and SVG print without it.")
    # Names of their own, both: ImageMagick reads % in a file name as a format escape ("10%d" is "100"); lp gets the
    # title apart
    png, src = os.path.join(outdir, "print.png"), os.path.join(outdir, "picture")
    os.symlink(os.path.abspath(path), src)
    try:
        r = subprocess.run(["magick", f"{magick_coder or coder(path)}:{src}[0]", "-auto-orient", png],
                           capture_output=True, text=True, timeout=CONVERT_IMAGE_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise CupsError(f"ImageMagick didn't turn {os.path.basename(path)} into a PNG in {CONVERT_IMAGE_TIMEOUT} s")
    if r.returncode or not os.path.isfile(png):
        lines = [ln for ln in (r.stderr or r.stdout).splitlines() if ln.strip()]
        raise CupsError(f"Couldn't turn {os.path.basename(path)} into a PNG to print"
                        + (f": {lines[-1].strip()}" if lines else ""))
    return png


def destination(name):
    """The queue to print to: the one named (cups.find), else the default. Never a guess between several."""
    if name:
        return cups.find(name)
    default = cups.default_name()
    if not default:
        raise CupsError("No default printer: name one with --printer (nightdrive printers list), "
                        "or set it with nightdrive printers default NAME")
    return default


def lp(dest, path, title, options=()):
    """Sends one file with lp and returns the job's id (lp says "request id is QUEUE-42 (1 file(s))")."""
    out = cups.run(["lp", "-d", dest, "-t", title, *options, "--", path], timeout=120)
    m = re.search(r"request id is (\S+)-(\d+)", out)
    if not m:
        raise CupsError(f"lp didn't say which job it made: {out.strip() or 'no output'}")
    return int(m.group(2))


def print_file(path, printer=None, copies=1, duplex=None, pages=None):
    """Prints a file: {job, printer, file, converted}. duplex: long, short, off or None (the printer's default)."""
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise CupsError(f"No file {path}")
    if not 1 <= copies <= MAX_COPIES:
        raise CupsError(f"Copies: 1 to {MAX_COPIES}")
    if pages is not None and not PAGES_RE.match(pages.replace(" ", "")):
        raise CupsError(f"Pages {pages!r}: give them as 1-3,5 or 8-")
    if duplex is not None and duplex not in SIDES:
        raise CupsError(f"Duplex {duplex!r}: long, short or off")
    what = kind(path)
    if what is None:
        raise CupsError(f"{os.path.basename(path)} isn't something to print ({mime_type(path) or 'unknown type'}): "
                        "PDFs, images, text and Office documents are")
    dest = destination(printer)
    options = ["-n", str(copies)]
    if duplex:
        options += ["-o", f"sides={SIDES[duplex]}"]
    pages = pages.replace(" ", "") if pages else None
    # IPP's names are UTF-8: a name that isn't (Latin-1 from an old USB stick, sent by Files with --wire) goes to CUPS
    # as a job title with U+FFFD for the byte, and through a link so named, as lp names the document after its file
    # (#4895). The file itself is printed as it is.
    name = os.path.basename(path)
    title = os.fsencode(name).decode("utf-8", "replace")
    with tempfile.TemporaryDirectory(prefix="nightdrive-print-") as tmp:
        src = path
        if title != name:
            os.mkdir(os.path.join(tmp, "doc"))
            src = os.path.join(tmp, "doc", title)
            os.symlink(path, src)
        if what == "office":
            src = to_pdf(src, tmp)
        elif what == "image":
            src = to_png(src, tmp)
        attrs = urf.attributes(dest)
        if urf.needed(attrs):
            # Rendered here with the page count CUPS leaves out (urf.py): the pages are in it, so no -P
            mime = mime_type(src) or ""
            ready = urf.prepare(src, mime, tmp, attrs, pages, duplex)
            if ready is None:  # an SVG or PNM: a PNG first, which cups-filters makes a PDF of
                png = to_png(src, tmp, "svg" if "svg" in mime else "pnm")
                ready = urf.prepare(png, "image/png", tmp, attrs, pages, duplex)
            src, pages = ready, None
        job = lp(dest, src, title, options + (["-P", pages] if pages else []))
    return {"job": job, "printer": dest, "file": path, "converted": what != "direct"}


def testpage(printer=None):
    """CUPS's test page on the printer: {job, printer}."""
    dest = destination(printer)
    page = TESTPAGE if os.path.isfile(TESTPAGE) else TESTPAGE_PDF
    attrs = urf.attributes(dest)
    if not urf.needed(attrs):
        return {"job": lp(dest, page, "Test page"), "printer": dest}
    with tempfile.TemporaryDirectory(prefix="nightdrive-print-") as tmp:
        mime = "application/vnd.cups-banner" if page == TESTPAGE else "application/pdf"
        return {"job": lp(dest, urf.prepare(page, mime, tmp, attrs), "Test page"), "printer": dest}


def cancel(job=None, everything=False, printer=None):
    """Cancels one job (its number, or QUEUE-N as lp prints it) or every waiting one (of one printer): {canceled}."""
    if everything:
        dest = cups.find(printer) if printer else None
        waiting = [j["id"] for j in cups.jobs() if dest is None or j["printer"] == dest]
        if waiting:
            cups.run(["cancel", "-a"] + ([dest] if dest else []))
        return {"canceled": waiting}
    m = re.fullmatch(r"(?:.+-)?(\d+)", str(job or "").strip())
    if not m:
        raise CupsError(f"Job {job!r}: give its number (nightdrive printers jobs)")
    cups.run(["cancel", m.group(1)])
    return {"canceled": [int(m.group(1))]}


def make_default(dest):
    """Makes a queue this user's default (lpoptions -d, in ~/.cups/lpoptions), without remembering it: what
    nightdrive-printers.service does when the network changes (service.py)."""
    cups.run(["lpoptions", "-d", dest])


def set_default(name):
    """A person's choice: makes the printer the default and remembers it for this Wi-Fi and as the latest choice
    (choose.py), so nightdrive-printers.service picks it again here: {default, network}."""
    dest = cups.find(name)
    make_default(dest)
    d = next((d for d in cups.destinations() if d["name"] == dest), {"name": dest, "uri": None})
    ssid = network.ssid()
    choose.save(choose.remember(choose.load(), ssid, cups.printer(d)))
    return {"default": dest, "network": ssid}
