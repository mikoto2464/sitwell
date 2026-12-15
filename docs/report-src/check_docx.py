"""Docx-level checks: caption numbering per chapter, every figure/table mentioned in text, citations."""
import re
import sys

import docx
from docx.oxml.ns import qn

CAPTION = re.compile(r"^(图|表)\s*([0-9A-Z]+)-(\d+)")
MENTION = re.compile(r"(图|表)\s*([0-9A-Z]+)-(\d+)(?:\s*(?:至|～|~|—|–|-|到)\s*(?:\1)?\s*\2-(\d+))?")


def para_texts(d):
    body = d.element.body
    for p in body.iter(qn("w:p")):
        st = p.find(".//" + qn("w:pStyle"))
        yield (st.get(qn("w:val")) if st is not None else ""), "".join(t.text or "" for t in p.iter(qn("w:t"))), p


def main(path):
    d = docx.Document(path)
    caps, mentioned, problems = [], set(), []
    cited, refs, in_refs = set(), [], False
    for style, text, p in para_texts(d):
        if style in ("a6",) and CAPTION.match(text):
            m = CAPTION.match(text)
            caps.append((m.group(1), m.group(2), int(m.group(3))))
            continue
        if text.strip() in ("参考文献", "参考资料"):
            in_refs = True
            continue
        if in_refs and re.match(r"^\[\d+\]", text):
            refs.append(int(re.match(r"^\[(\d+)\]", text).group(1)))
            continue
        if text.strip() == "附录":
            in_refs = False
        for m in MENTION.finditer(text):
            kind, ch, a, b = m.group(1), m.group(2), int(m.group(3)), m.group(4)
            for n in range(a, (int(b) if b else a) + 1):
                mentioned.add((kind, ch, n))
        for r in p.iter(qn("w:r")):
            va = r.find(qn("w:rPr") + "/" + qn("w:vertAlign"))
            if va is not None and va.get(qn("w:val")) == "superscript":
                t = "".join(x.text or "" for x in r.iter(qn("w:t")))
                for grp in re.findall(r"\[([\d,，–-]+)\]", t):
                    for part in re.split(r"[,，]", grp):
                        if re.search(r"[–-]", part):
                            lo, hi = map(int, re.split(r"[–-]", part))
                            cited.update(range(lo, hi + 1))
                        elif part:
                            cited.add(int(part))
    by = {}
    for kind, ch, n in caps:
        by.setdefault((kind, ch), []).append(n)
    for (kind, ch), nums in by.items():
        if nums != list(range(1, len(nums) + 1)):
            problems.append(f"{kind} numbering in chapter {ch}: {nums}")
    existing = set(caps)
    for kind, ch, n in sorted(mentioned - existing):
        problems.append(f"text mentions {kind} {ch}-{n}, which does not exist")
    for kind, ch, n in caps:
        if (kind, ch, n) not in mentioned:
            problems.append(f"{kind} {ch}-{n} never referred to in text")
    if refs:
        if refs != list(range(1, len(refs) + 1)):
            problems.append(f"reference numbering: {refs}")
        if set(refs) - cited:
            problems.append(f"uncited references: {sorted(set(refs) - cited)}")
        if any(c > len(refs) for c in cited):
            problems.append(f"citations beyond list: {sorted(c for c in cited if c > len(refs))}")
    print(f"{path.split('/')[-1]}: {len(caps)} captions, {len(refs)} refs -> {'OK' if not problems else problems}")
    return problems


if __name__ == "__main__":
    sys.exit(1 if sum(len(main(p)) for p in sys.argv[1:]) else 0)
