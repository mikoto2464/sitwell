"""Final pass: make TOC page numbers match the rendered (LibreOffice) layout exactly.

For each .docx: render to PDF, find the printed footer page of every heading (in TOC order),
rewrite the page-number run of each TOC entry, save, and repeat until stable (max 4 rounds).
Usage: python fix_toc.py doc1.docx [doc2.docx ...]
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

import docx
from docx.oxml.ns import qn

from docbuild import SOFFICE


def render(path: Path, outdir: Path) -> list[str]:
    subprocess.run(["python3", SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(outdir), str(path)],
                   check=True, capture_output=True, timeout=600)
    raw = subprocess.run(["pdftotext", "-layout", str(outdir / (path.stem + ".pdf")), "-"],
                         capture_output=True, text=True, check=True).stdout
    return raw.split("\f")


def footer(page: str) -> str | None:
    lines = [line.strip() for line in page.splitlines() if line.strip()]
    return lines[-1] if lines and re.fullmatch(r"\d+|[IVXLC]+", lines[-1]) else None


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def toc_entries(d) -> list[tuple[object, str, object]]:
    """(paragraph, label text, page-number w:t element) for every TOC paragraph."""
    out = []
    for p in d.element.body.iter(qn("w:p")):
        st = p.find(".//" + qn("w:pStyle"))
        if st is None or st.get(qn("w:val")) not in ("TOC1", "TOC2", "TOC3"):
            continue
        ts = list(p.iter(qn("w:t")))
        if len(ts) >= 2 and re.fullmatch(r"\d*", ts[-1].text or ""):
            out.append((p, "".join(t.text or "" for t in ts[:-1]).strip(), ts[-1]))
    return out


def fix(path: Path) -> int:
    changed_total = 0
    for _ in range(4):
        d = docx.Document(str(path))
        entries = toc_entries(d)
        with tempfile.TemporaryDirectory() as tmp:
            pages = render(path, Path(tmp))
        labels = [footer(p) for p in pages]
        body = next(i for i, lab in enumerate(labels) if lab and lab.isdigit())
        cursor, changed = body, 0
        for _, label, t in entries:
            key = norm(label)
            found = next((i for i in range(cursor, len(pages)) if key in norm(pages[i])), None)
            if found is None or not (labels[found] or "").isdigit():
                print(f"  ! {path.name}: heading not found: {label}")
                continue
            cursor = found
            if t.text != labels[found]:
                t.text = labels[found]
                changed += 1
        if not changed:
            break
        d.save(str(path))
        changed_total += changed
    print(f"{path.name}: {len(entries)} TOC entries, {changed_total} page number(s) corrected")
    return changed_total


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        fix(Path(arg))
