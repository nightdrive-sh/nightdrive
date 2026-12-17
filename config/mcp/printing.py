#!/usr/bin/python3 -I
"""Claude's printing tools (tools/printing.json, Dashboard #3688): `nightdrive printers` (config/printers) behind the
rules every tool with a path keeps, and the lines Nightdrive's card shows before a print or a cancel.

Printing is an `act`: it uses paper and toner, and what it prints lies on a tray others may see, so every call waits
on the card whatever Access says. The card names the printer the call will really use (the default by network when
Claude names none, which Claude can't know) and what the file is. The print then refuses when that printer is no
longer the one it would use (the Wi-Fi changed meanwhile): the user allows what they saw (NIGHTDRIVE_MCP_CARD).

  printing.py list                                  {printers: [… label], jobs: […]}
  printing.py card FILE [--printer NAME]            the card's rows: {"File": …, "Printer": …}
  printing.py print FILE [--printer NAME] [--copies N] [--duplex long|short|off] [--pages 1-3,5]
                                                    {job, printer, printer_label, file, converted}
  printing.py cancel-card JOB                       {"Job": …, "Printer": …, "State": …}
  printing.py cancel JOB                            {canceled: [id]}

Errors go to stderr with exit 1, worded for Claude to read back.
"""
import argparse
import json
import os
import subprocess
import sys

# config/printers beside this folder, wherever ~/.config/mcp links from
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "printers"))
import cups  # noqa: E402
import send  # noqa: E402
from cups import CupsError  # noqa: E402

PDFINFO_TIMEOUT = 10  # seconds pdfinfo may take to count a PDF's pages


def label(p):
    """A printer as a person knows it (cli.label): the name it announces, else the queue's."""
    return p["dnssd_name"] or p["info"] or p["name"]


def human(size):
    """Bytes as Files shows them (decimal units, one decimal), as Ferry's send-files does."""
    for unit in ("bytes", "kB", "MB", "GB"):
        if size < 999.95 or unit == "GB":
            return f"{size} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1000


def checked(path):
    """The one file a path names, resolved, if Claude may use it (`nightdrive files check`: the folders in Access ›
    Apps and files, nothing hidden, no link out of home). A folder isn't printed whole: one file per call."""
    if os.path.isdir(os.path.expanduser(path)):
        raise CupsError(f"{path} is a folder: print_file prints one file per call")
    try:
        r = subprocess.run(["nightdrive", "files", "check", "--json", "--", path], capture_output=True, text=True)
    except OSError as e:   # fail closed: what can't be checked isn't printed
        raise CupsError(f"{path} couldn't be checked ({e}): nothing was printed")
    if r.returncode != 0:
        raise CupsError(r.stderr.strip() or f"{path} couldn't be checked: nothing was printed")
    files = json.loads(r.stdout)["files"]
    if len(files) != 1:
        raise CupsError(f"{path} isn't one file: nothing was printed")
    return files[0]


def chosen(name):
    """The printer a call uses: {name, label, reasons}, the default when none is named (send.destination)."""
    dest = send.destination(name)
    d = next((d for d in cups.destinations() if d["name"] == dest), {"name": dest, "uri": None})
    p = cups.printer(d)
    return {"name": dest, "label": label(p), "state": p["state"], "reasons": [r["text"] for r in p["reasons"]]}


def pages_of(path):
    """A PDF's pages (pdfinfo), else None: a text's depend on the printer, an Office document's on LibreOffice."""
    try:
        out = subprocess.run(["pdfinfo", "--", path], capture_output=True, text=True, timeout=PDFINFO_TIMEOUT).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    return None


def describe(path):
    """What the file is, for the card: "PDF · 3 pages · 120.4 kB"."""
    what = send.kind(path)
    if what is None:
        raise CupsError(f"{os.path.basename(path)} isn't something to print ({send.mime_type(path) or 'unknown type'}):"
                        " PDFs, images, text and Office documents are")
    kind = send.mime_type(path) or ""
    parts = []
    if kind == "application/pdf":
        parts.append("PDF")
        n = pages_of(path)
        if n:
            parts.append(f"{n} page{'s' if n != 1 else ''}")
    elif kind.startswith("image/"):
        parts.append("Image, 1 page")
    elif what == "office":
        parts.append("Office document (LibreOffice makes it a PDF first)")
    else:
        parts.append("Text")
    parts.append(human(os.path.getsize(path)))
    return " · ".join(parts)


def printer_line(p):
    """The card's printer: its name, and what it says when that isn't plain idle (toner low, out of paper)."""
    notes = ([] if p["state"] in ("idle", "printing") else [p["state"]]) + p["reasons"]
    return p["label"] + "".join(f" · {n}" for n in notes)


def card(path, printer):
    real = checked(path)
    return {"File": f"{os.path.basename(real)} · {describe(real)}", "Printer": printer_line(chosen(printer))}


def print_it(path, printer, copies, duplex, pages):
    real = checked(path)
    p = chosen(printer)
    said = json.loads(os.environ.get("NIGHTDRIVE_MCP_CARD") or "{}").get("Printer")
    # Only the name counts: a printer whose toner ran low since the card is still the one the user allowed
    if said is not None and said.split(" · ")[0] != p["label"]:
        raise CupsError(f"Nothing was printed: the card said {said.split(' · ')[0]}, but the printer now is "
                        f"{p['label']} (the network changed?). Ask again, naming the printer.")
    out = send.print_file(real, p["name"], copies, duplex, pages)
    return {**out, "printer_label": p["label"]}


def job_of(job):
    """A job waiting or printing, by its number: what the cancel card shows."""
    try:
        want = int(str(job).rsplit("-", 1)[-1])
    except ValueError:
        raise CupsError(f"Job {job!r}: give its number from printers_list's jobs")
    found = next((j for j in cups.jobs() if j["id"] == want), None)
    if not found:
        raise CupsError(f"No job {want} waiting or printing (printers_list's jobs has them)")
    return found


def cancel_card(job):
    j = job_of(job)
    by = {d["name"]: d for d in cups.destinations()}
    d = by.get(j["printer"])
    name = label(cups.printer(d)) if d else (j["printer"] or "?")
    return {"Job": j["title"] or f"Job {j['id']}", "Printer": name, "State": j["state"]}


def listing():
    printers = cups.printers()
    return {"printers": [{**p, "label": label(p)} for p in printers], "jobs": cups.jobs()}


def parser():
    p = argparse.ArgumentParser(prog="printing.py", description="Claude's printing tools.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("card", "print"):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--printer")
        if name == "print":
            s.add_argument("--copies", type=int, default=1)
            s.add_argument("--duplex", choices=sorted(send.SIDES))
            s.add_argument("--pages")
    for name in ("cancel-card", "cancel"):
        sub.add_parser(name).add_argument("job")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        if a.cmd == "list":
            out = listing()
        elif a.cmd == "card":
            out = card(a.file, a.printer)
        elif a.cmd == "print":
            out = print_it(a.file, a.printer, a.copies, a.duplex, a.pages)
        elif a.cmd == "cancel-card":
            out = cancel_card(a.job)
        else:
            out = send.cancel(job_of(a.job)["id"])
    except CupsError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
