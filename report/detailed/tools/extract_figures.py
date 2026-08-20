# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Extract the technical diagrams from the internship report at 300 DPI.

Run from this directory:  python extract_figures.py [path-to-source.pdf]

The source figures are vector (that PDF embeds no raster images at all), so each
one is rendered from the bounding box of the vector drawings that belong to it.
Getting that box right took four attempts, and each failure is worth knowing
before touching this file:

 1. Merging every nearby text block pulled in the running header
    ("Chapitre 3 - EMSI Aptiv Tanger") and whole body paragraphs.
 2. Using vector bounds alone clipped labels that straddle the drawing edge:
    "Administrateur" came out as "ministrateur".
 3. Two figures on one page: artwork for the lower one must be bounded BELOW
    the previous figure's caption, or it swallows the figure above it.
 4. Excluding everything above a FIXED fraction of page height (12%) to skip
    the running header also cut the top row of several diagrams — the Gantt
    chart's "Semaine 1..6" headers, sequence-diagram lifeline boxes, and the
    class-name bars of the class diagram. The header text actually ends around
    y=44 while artwork starts around y=71, so the fixed floor at y=101 was
    below the artwork, not above it.

The working rule: measure where the running header really ends (text blocks in
the top 7% of the page), take the vector drawings between there and the
caption, then grow the box to hold any text that strictly intersects it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import fitz  # PyMuPDF

DEFAULT_SRC = r"C:\Users\yassi\Desktop\SCreanShot\RapportStageFInal.pdf"
DST = Path(__file__).resolve().parent.parent / "figures"
DPI = 300

# Only text this high on the page is the running header. Measured, not guessed:
# the header sits at y=35-45 on a 842pt page (5.3%), the topmost artwork at
# y=71 (8.4%). 7% separates them with room on both sides.
HEADER_BAND = 0.07

WANTED = {
    "1.1":  "20-org-structure.png",
    "2.1":  "22-scrum-cycle.png",
    "2.2":  "23-gantt.png",
    "3.1":  "13-usecase-technician.png",
    "3.2":  "14-usecase-admin.png",
    "3.3":  "24-seq-record-intervention.png",
    "3.4":  "25-seq-handover.png",
    "3.5":  "12-architecture.png",
    "3.6":  "26-seq-whitebox-start.png",
    "3.7":  "27-seq-whitebox-kpi.png",
    "4.1":  "29-usecase-r2.png",
    "4.2":  "15-class-diagram.png",
    "4.3":  "30-predictive-pipeline.png",
    "4.4":  "31-training-window.png",
    "4.5":  "32-rolling-backtest.png",
    "4.6":  "33-assistant-architecture.png",
    "4.7":  "34-weekly-report-flow.png",
}

CAP = re.compile(r"FIGURE\s*([0-9]+\.[0-9]+)", re.I)


def captions(page) -> dict[str, fitz.Rect]:
    """Every figure caption on the page: {number: rect}."""
    found: dict[str, fitz.Rect] = {}
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text = block[:5]
        match = CAP.search(" ".join(text.split()))
        if match:
            found.setdefault(match.group(1), fitz.Rect(x0, y0, x1, y1))
    return found


def header_floor(page) -> float:
    """Bottom of the running header, below which real artwork may begin."""
    band = page.rect.y0 + page.rect.height * HEADER_BAND
    bottoms = [b[3] for b in page.get_text("blocks") if b[3] < band]
    return (max(bottoms) + 3) if bottoms else page.rect.y0


def artwork_bbox(page, cap: fitz.Rect, floor: float) -> fitz.Rect | None:
    """Vector drawings between `floor` and the caption, grown to hold labels."""
    box = None
    for drawing in page.get_drawings():
        r = drawing["rect"]
        if r.y1 > cap.y0 - 2 or r.y0 < floor:
            continue
        if r.width < 2 or r.height < 2:
            continue
        # A full-width hairline is a rule, not part of the diagram.
        if r.width > page.rect.width * 0.92 and r.height < 3:
            continue
        box = r if box is None else box | r
    if box is None:
        return None

    # Actor names and class titles can straddle the edge of the drawing box.
    # Pull in text that INTERSECTS it — strictly, with no expansion, so the
    # running header and surrounding paragraphs stay out. Iterate: a widened
    # box may now touch further labels.
    for _ in range(3):
        grown = box
        for block in page.get_text("blocks"):
            r = fitz.Rect(block[:4])
            if r.y1 > cap.y0 - 2 or r.y0 < floor:
                continue
            if r.intersects(box):
                grown = grown | r
        if grown == box:
            break
        box = grown
    return box


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
    if not Path(src).is_file():
        print(f"source PDF not found: {src}")
        return 1
    DST.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(src)
    zoom = DPI / 72
    ok = miss = 0

    for fignum, out in WANTED.items():
        # The number also appears in body text as a cross-reference
        # ("...voir FIGURE 3.8..."), which is not the caption. Try every page
        # that mentions it and keep the first with artwork above the mention.
        page_no = cap = box = None
        for i in range(doc.page_count):
            caps = captions(doc[i])
            if fignum not in caps:
                continue
            page, candidate = doc[i], caps[fignum]
            floor = header_floor(page)
            # A second figure on the same page: bound below the caption above.
            for other, r in caps.items():
                if other != fignum and r.y1 < candidate.y0:
                    floor = max(floor, r.y1 + 2)
            found = artwork_bbox(page, candidate, floor)
            if found is not None and not found.is_empty:
                page_no, cap, box = i, candidate, found
                break

        if box is None:
            print(f"  MISS  FIG {fignum}: no artwork found on any page")
            miss += 1
            continue

        page = doc[page_no]
        box = (box + (-4, -4, 4, 4)) & page.rect
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=box, alpha=False)
        pix.save(str(DST / out))
        print(f"  OK    FIG {fignum:>4} p{page_no + 1:>3} -> {out:<34} {pix.width}x{pix.height}px")
        ok += 1

    print(f"\n{ok} extracted, {miss} missing -> {DST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
