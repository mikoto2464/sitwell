"""Check rendered report PDFs: TOC page numbers, footer continuity, caption numbering, citations.

Usage: python check_pdf.py OUT_DIR doc1.docx [doc2.docx ...]
Converts each .docx to PDF with LibreOffice into OUT_DIR, then reports problems. Exit 1 on any problem.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from docbuild import SOFFICE

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}
CAP = re.compile(r"^\s*(图|表)\s*(\d+|[A-Z])-(\d+)\s{1,3}\S")


def pages_of(pdf: Path) -> list[str]:
    raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    return raw.split("\f")[:-1] if raw.endswith("\f") else raw.split("\f")


def footer_label(page: str) -> str | None:
    lines = [l.strip() for l in page.splitlines() if l.strip()]
    if not lines:
        return None
    last = lines[-1]
    return last if re.fullmatch(r"\d+|[IVX]+", last) else None


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def check(docx: Path, out: Path) -> list[str]:
    subprocess.run(["python3", SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(docx)],
                   check=True, capture_output=True, timeout=600)
    pdf = out / (docx.stem + ".pdf")
    pages = pages_of(pdf)
    labels = [footer_label(p) for p in pages]
    problems: list[str] = []

    # --- footer continuity: roman front matter then arabic from 1, no gaps
    arabic = [(i, int(l)) for i, l in enumerate(labels) if l and l.isdigit()]
    if arabic:
        if arabic[0][1] != 1:
            problems.append(f"body starts at page label {arabic[0][1]} (expected 1)")
        for (i0, a), (i1, b) in zip(arabic, arabic[1:]):
            if b != a + (i1 - i0):
                problems.append(f"footer jump {a}->{b} at physical page {i1 + 1}")
    missing = [i + 1 for i, l in enumerate(labels) if l is None and i > 0]
    if missing:
        problems.append(f"pages without footer number: {missing[:8]}")

    # --- TOC entries vs actual heading pages
    toc_pages = [i for i, p in enumerate(pages) if "目录" in p.splitlines()[0:6].__str__() or re.search(r"^\s*目\s*录\s*$", p, re.M)]
    entries = []
    for i in range(len(pages)):
        if labels[i] and not labels[i].isdigit():
            for line in pages[i].splitlines():
                m = re.match(r"^\s*((?:\d+(?:\.\d+)*\s+)?\S.*?)\s*\.{3,}\s*(\d+)\s*$", line)
                if m:
                    entries.append((m.group(1).strip(), int(m.group(2))))
    body_start = arabic[0][0] if arabic else 0
    label_of = {i: int(l) for i, l in enumerate(labels) if l and l.isdigit()}
    cursor = body_start
    for title, page in entries:
        key = norm(title)
        found = None
        for i in range(cursor, len(pages)):
            if key in norm(pages[i]):
                found = i
                break
        if found is None:
            problems.append(f"TOC entry not found in body: {title}")
            continue
        cursor = found
        if label_of.get(found) != page:
            problems.append(f"TOC says {title!r} p.{page}, actually p.{label_of.get(found)}")

    # --- captions: consecutive per chapter, each referenced in text
    body = "\n".join(pages[body_start:])
    caps: dict[tuple[str, str], list[int]] = {}
    seen_captions = set()
    for line in body.splitlines():
        m = CAP.match(line)
        if m:
            kind, ch, n = m.group(1), m.group(2), int(m.group(3))
            caps.setdefault((kind, ch), []).append(n)
            seen_captions.add(f"{kind} {ch}-{n}")
    for (kind, ch), nums in caps.items():
        if nums != list(range(1, len(nums) + 1)):
            problems.append(f"{kind} numbering in chapter {ch} not consecutive: {nums}")
    flat = norm(body)
    for cap in sorted(seen_captions):
        if flat.count(norm(cap)) < 2:  # caption itself + at least one mention
            problems.append(f"{cap} is never referred to in the text")

    # --- citations
    refs_part = body.split("参考文献")[-1] if "参考文献" in body else body.split("参考资料")[-1]
    ref_nums = [int(n) for n in re.findall(r"^\s*\[(\d+)\]", refs_part, re.M)]
    cited = {int(x) for grp in re.findall(r"\[(\d+(?:[,，–-]\d+)*)\]", body.split("参考文献")[0] if "参考文献" in body else body.split("参考资料")[0])
             for x in re.split(r"[,，–-]", grp)}
    if ref_nums:
        if ref_nums != list(range(1, len(ref_nums) + 1)):
            problems.append(f"reference list numbering broken: {ref_nums}")
        uncited = sorted(set(ref_nums) - cited)
        dangling = sorted(c for c in cited if c > len(ref_nums))
        if uncited:
            problems.append(f"references never cited: {uncited}")
        if dangling:
            problems.append(f"citations beyond the list: {dangling}")
    print(f"{docx.name}: {len(pages)} pages, {len(entries)} TOC entries, "
          f"{sum(len(v) for v in caps.values())} captions, {len(ref_nums)} refs -> {'OK' if not problems else str(len(problems)) + ' problem(s)'}")
    for p in problems:
        print("   -", p)
    return problems


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    bad = sum(len(check(Path(d), out)) for d in sys.argv[2:])
    sys.exit(1 if bad else 0)
