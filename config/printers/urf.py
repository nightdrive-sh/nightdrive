"""Apple Raster (URF) made here for a printer that takes nothing else (send.py, #4930).

Some driverless printers (a Samsung C43x) take only image/urf: no PDF, no PWG Raster. CUPS's filter for them,
libcupsfilters 2.1.1's cfFilterGhostscript, runs Ghostscript's appleraster device without the job's page count, so the
URF's UNIRAST header says 0 pages, and such a printer answers "URF Decoding fail" (the same URF with the count set
printed). Under a PPD no lp option reaches that count (job-impressions does only without one). So for such a printer
the job is rendered here, with Ghostscript and the count, and lp gets the .urf: the driverless PPD passes image/urf to
the printer as it is ("image/urf image/urf 100 -"). Copies and sides stay IPP attributes for the printer; the pages
picked are rendered here, so lp isn't given -P."""
import os
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import cups
import urf_size
from cups import CupsError

FORMAT_TEST = "format.test"       # ipptool request for the attributes below
PPD_URL = "http://localhost:631/printers/{}.ppd"  # CUPS serves each queue's PPD (its file is root's)
PPD_TIMEOUT = 5                   # seconds for the local scheduler
FILTER_DIR = "/usr/lib/cups/filter"  # cups-filters' filters (CUPS's ServerBin on Fedora, any architecture)
RENDER_TIMEOUT = 300              # seconds Ghostscript may take for one document
COUNT_TIMEOUT = 60                # seconds to count a PDF's pages
DEFAULT_MEDIA = "iso_a4_210x297mm"  # when the printer doesn't say its media-default
DEFAULT_DPI = 300                 # when urf-supported has no RS
SRGB, SGRAY = 19, 18              # cupsColorSpace: sRGB (URF's SRGB24) and sGray (W8)
# What gs reads as it is, and the cups-filters filter that turns the rest into a PDF without a PPD
FILTERS = {"text/": "texttopdf", "image/png": "imagetopdf", "image/jpeg": "imagetopdf", "image/tiff": "imagetopdf",
           "application/vnd.cups-banner": "bannertopdf"}


def attributes(dest):
    """What decides the rendering, in IPP's words (document-format-supported, urf-supported, media-default,
    print-color-mode-default, sides-default). A queue added for good has them in its PPD, read from the local CUPS
    without the printer (asleep, it would answer too late); a temporary one (dnssd://, no PPD yet) is asked over IPP.
    None when neither answers: CUPS prints it as before."""
    ppd = queue_ppd(dest)
    if ppd is not None:
        return from_ppd(ppd)
    uri = next((d["uri"] for d in cups.destinations() if d["name"] == dest), None)
    uri = cups.ipp_uri(uri)
    if not uri or not uri.startswith(("ipp://", "ipps://")):
        return None
    groups = cups.ipp(uri, FORMAT_TEST)
    return groups[0] if groups else None


def queue_ppd(dest):
    """The queue's PPD as text, or None (a temporary queue, CUPS not answering)."""
    try:
        with urllib.request.urlopen(PPD_URL.format(urllib.parse.quote(dest, safe="")), timeout=PPD_TIMEOUT) as r:
            return r.read().decode("utf-8", "replace")
    except (OSError, ValueError, urllib.error.URLError):
        return None


def from_ppd(ppd):
    """A PPD's answers as attributes(): URF only when it passes image/urf to the printer as it is (CUPS's driverless
    PPD for a URF-only printer) and neither PDF nor PWG Raster; a maker's driver PPD has its own filter and is left
    to it."""
    passed = set(re.findall(r'^\*cupsFilter2:\s*"(\S+) \1 \d+ -"', ppd, re.M))
    formats = ["image/urf"] if "image/urf" in passed else []
    formats += [f for f in ("application/pdf", "image/pwg-raster") if f in passed]
    urf_ = re.search(r'^\*cupsUrfSupported:\s*"([^"]*)"', ppd, re.M)
    attrs = {"document-format-supported": formats, "urf-supported": urf_.group(1).split(",") if urf_ else []}
    size = re.search(r"^\*DefaultPageSize:\s*(\S+)", ppd, re.M)
    dims = size and re.search(rf"^\*PageSize {re.escape(size.group(1))}[/:].*?PageSize\s*\[\s*([\d.]+)\s+([\d.]+)",
                              ppd, re.M)
    if dims:  # points as a PWG size in mm, which page_size() reads
        w, h = (float(v) * 25.4 / 72 for v in dims.groups())
        attrs["media-default"] = f"custom_{w:.2f}x{h:.2f}mm"
    color = re.search(r"^\*DefaultColorModel:\s*(\S+)", ppd, re.M)
    attrs["print-color-mode-default"] = "monochrome" if color and color.group(1) == "Gray" else "color"
    duplex = re.search(r"^\*DefaultDuplex:\s*(\S+)", ppd, re.M)
    attrs["sides-default"] = {"DuplexNoTumble": "two-sided-long-edge", "DuplexTumble": "two-sided-short-edge"}.get(
        duplex.group(1) if duplex else "", "one-sided")
    return attrs


def needed(attrs):
    """True for a printer that takes URF and neither of the formats CUPS renders right (PDF, PWG Raster)."""
    formats = set(cups.as_list((attrs or {}).get("document-format-supported")))
    return "image/urf" in formats and not formats & {"application/pdf", "image/pwg-raster"}


def page_size(media):
    """A PWG media name's size in points (iso_a4_210x297mm, na_letter_8.5x11in); A4 for one without a size."""
    m = re.search(r"_(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm|in)$", media or "")
    if not m:
        return page_size(DEFAULT_MEDIA)
    unit = 72 / 25.4 if m.group(3) == "mm" else 72
    return round(float(m.group(1)) * unit, 2), round(float(m.group(2)) * unit, 2)


def raster(attrs):
    """(dpi, cupsColorSpace) from urf-supported: its lowest resolution (RS300-600 → 300, CUPS's Normal), sRGB unless
    the printer takes only gray, or gray when it takes gray and prints monochrome by default."""
    urf = cups.as_list(attrs.get("urf-supported"))
    rs = next((v[2:] for v in urf if v.startswith("RS")), "")
    dpi = min((int(x) for x in rs.split("-") if x.isdigit()), default=DEFAULT_DPI)
    gray = "W8" in urf
    mono = str(attrs.get("print-color-mode-default", "")).startswith(("monochrome", "auto-monochrome"))
    return dpi, (SGRAY if gray and (mono or "SRGB24" not in urf) else SRGB)


def picked(spec, total):
    """The pages lp -P's spec (1-3,5,8-) picks of total, in order, each once, as Ghostscript's PageList takes them."""
    if not spec:
        return list(range(1, total + 1))
    out = set()
    for part in spec.split(","):
        first, _, last = part.partition("-")
        end = int(last) if last else total if "-" in part else int(first)
        out.update(range(max(int(first), 1), min(end, total) + 1))  # lp -P has no page 0
    return sorted(out)


def pdf_pages(pdf):
    """The PDF's number of pages, by Ghostscript."""
    try:
        r = subprocess.run(["gs", "-q", "-dNODISPLAY", "-dSAFER", "-dBATCH", "-dNOPAUSE", f"--permit-file-read={pdf}",
                            "-c", f"({ps_string(pdf)}) (r) file runpdfbegin pdfpagecount = quit"],
                           capture_output=True, text=True, timeout=COUNT_TIMEOUT, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise CupsError("Printing to this printer needs Ghostscript (sudo dnf install ghostscript)")
    except subprocess.TimeoutExpired:
        raise CupsError(f"Ghostscript didn't count the pages in {COUNT_TIMEOUT} s")
    lines = r.stdout.strip().splitlines()
    if r.returncode or not lines or not lines[-1].isdigit():
        raise CupsError("Ghostscript couldn't read the PDF to print: " + (r.stderr.strip().splitlines() or ["?"])[-1])
    return int(lines[-1])


def ps_string(text):
    """text as the inside of a PostScript string: a name with ( ) or \\ in it."""
    return re.sub(r"([()\\])", r"\\\1", text)


def to_pdf(src, mime, tmp, media):
    """src as a PDF Ghostscript renders: a PDF as it is, PostScript by Ghostscript, text, PNG, JPEG, TIFF and CUPS's
    test page banner by cups-filters' filter (no PPD: they take media as an option). None for any other type (the
    caller makes a PNG of a picture first)."""
    if mime == "application/pdf":
        return src
    pdf = os.path.join(tmp, "print.pdf")
    if mime == "application/postscript":
        args = ["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite", f"-sOutputFile={pdf}", src]
        run(args, "Ghostscript couldn't turn the PostScript into a PDF")
        return pdf
    name = next((f for t, f in FILTERS.items() if mime.startswith(t)), None)
    if not name:
        return None
    # A filter's arguments, as CUPS gives them: job, user, title, copies, options, file
    env = {"PATH": os.environ.get("PATH", "/usr/bin"), "TMPDIR": tmp, "CONTENT_TYPE": mime,
           "FINAL_CONTENT_TYPE": "application/pdf"}
    with open(pdf, "wb") as out:
        run([os.path.join(FILTER_DIR, name), "1", "nightdrive", "print", "1", f"media={media}", src],
            f"cups-filters' {name} couldn't make a PDF of it", stdout=out, env=env)
    return pdf


def run(args, error, **kw):
    try:
        r = subprocess.run(args, stderr=subprocess.PIPE, text=True, timeout=RENDER_TIMEOUT, stdin=subprocess.DEVNULL,
                           **({"stdout": subprocess.DEVNULL} | kw))
    except FileNotFoundError:
        raise CupsError(f"{error}: {os.path.basename(args[0])} isn't installed")
    except subprocess.TimeoutExpired:
        raise CupsError(f"{error} in {RENDER_TIMEOUT} s")
    if r.returncode:
        lines = [ln.strip() for ln in r.stderr.splitlines() if ln.strip() and not ln.startswith(("DEBUG", "INFO"))]
        raise CupsError(error + (f": {lines[-1]}" if lines else ""))


def render(pdf, out, attrs, pages=None, duplex=None):
    """The PDF as URF in out, on the printer's default paper (each page fitted and turned to it), with the count of
    pages in its header: that count."""
    total = pdf_pages(pdf)
    chosen = picked(pages, total)
    if not chosen:
        raise CupsError(f"Pages {pages}: the document has {total}")
    width, height = page_size(attrs.get("media-default"))
    dpi, space = raster(attrs)
    args = ["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=appleraster", f"-r{dpi}",
            f"-dcupsColorSpace={space}", "-dcupsBitsPerColor=8", f"-dcupsInteger0={len(chosen)}",
            f"-dDEVICEWIDTHPOINTS={width}", f"-dDEVICEHEIGHTPOINTS={height}", "-dFIXEDMEDIA", "-dPDFFitPage",
            f"-sOutputFile={out}"]
    if pages:
        args.append("-sPageList=" + ",".join(map(str, chosen)))
    if duplex is None:  # the printer's default, as CUPS takes it from the PPD
        duplex = {"two-sided-long-edge": "long", "two-sided-short-edge": "short"}.get(attrs.get("sides-default"))
    if duplex in ("long", "short"):
        args += ["-dDuplex=true"] + (["-dTumble=true"] if duplex == "short" else [])
    run(args + [pdf], "Ghostscript couldn't render the document for the printer")
    urf_size.fit(out)  # a little over 512 KiB, and a Samsung C43x can't read it (#5082)
    return len(chosen)


def prepare(src, mime, tmp, attrs, pages=None, duplex=None):
    """src as a .urf in tmp for a URF-only printer; None when it is a type to make a PNG of first."""
    pdf = to_pdf(src, mime, tmp, attrs.get("media-default") or DEFAULT_MEDIA)
    if pdf is None:
        return None
    out = os.path.join(tmp, "print.urf")
    render(pdf, out, attrs, pages, duplex)
    return out
