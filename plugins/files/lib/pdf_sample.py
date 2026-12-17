"""A PDF of several pages made for the tests (peek_test.py, app/pdfpages_test.py, #5358): page N says "Page N" in big
letters over a band of its own colour, so two pages' pictures differ. Written by hand with a cross-reference table, so
pdfinfo counts its pages without repairing it.

    pdf_sample.py OUT.pdf [PAGES]
"""
import sys

COLOURS = ("0.85 0.2 0.2", "0.2 0.6 0.3", "0.2 0.35 0.8", "0.8 0.6 0.1", "0.5 0.2 0.7")


def pdf(pages=3):
    """The PDF's bytes: A4-shaped pages, each with its number and a coloured band"""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{4 + 2 * i} 0 R" for i in range(pages)), pages),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"]
    for i in range(pages):
        draw = (f"{COLOURS[i % len(COLOURS)]} rg 0 560 420 160 re f "
                f"BT /F1 64 Tf 0 g 70 380 Td (Page {i + 1}) Tj ET")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 420 595] /Contents {5 + 2 * i} 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>")
        objs.append(f"<< /Length {len(draw)} >>\nstream\n{draw}\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    at = []
    for n, body in enumerate(objs, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{a:010d} 00000 n \n" for a in at).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as f:
        f.write(pdf(int(sys.argv[2]) if len(sys.argv) > 2 else 3))
