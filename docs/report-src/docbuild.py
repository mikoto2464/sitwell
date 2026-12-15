"""Rebuild the body of a competition report .docx while keeping its template front matter.

Keeps: cover page, header/footer, TOC position, revision-history table, page setup.
Replaces: everything from the first Heading 1 to the end of the body.

Usage (see build_*.py):
    r = Report("北极星-项目开发文档.docx")
    r.cover(version="0.21.0", date="2026-12-14")
    r.revision("依据 v0.21 架构重写正文", "0.21.0", "2026-12-14", "本次修订")
    r.h1("项目概述"); r.h2("项目背景"); r.p("正文……[1]")
    r.figure("figs/arch.png", "系统总体架构", width_cm=14)
    r.table("核心功能", ["模块", "说明"], rows, widths=[1, 3])
    r.references([...])
    r.save("out.docx")          # writes, renders with LibreOffice, fixes TOC page numbers
"""
from __future__ import annotations

import copy
import re
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SOFFICE = "/home/mikoto/.claude/plugins/cache/anthropic-agent-skills/document-skills/e4bb5d960d87/skills/docx/scripts/office/soffice.py"
TEXT_WIDTH_DXA = 11906 - 1800 - 1800  # A4 minus template margins
BODY_STYLE = "报告正文"
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[\d+(?:[-–,，]\s*\d+)*\])")


def _el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k), str(v))
    return e


def _style_id(el):
    s = el.find(".//" + qn("w:pStyle"))
    return s.get(qn("w:val")) if s is not None else None


def _text(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


_SCHEMA_ORDER = {
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription tblPrChange",
    "tblBorders": "top start left bottom end right insideH insideV",
    "tcBorders": "top start left bottom end right insideH insideV tl2br tr2bl",
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark headers cellIns cellDel cellMerge tcPrChange",
}


def normalize_schema_order(root):
    """Reorder (and de-duplicate) property children into OOXML schema order so Word opens the file without repair."""
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for tag, names in _SCHEMA_ORDER.items():
        rank = {n: i for i, n in enumerate(names.split())}
        for el in root.iter(w + tag):
            kids = list(el)
            last = {}
            for k in kids:
                last[k.tag] = k
            keep = [k for k in kids if last[k.tag] is k]
            keep.sort(key=lambda k: rank.get(k.tag.replace(w, ""), len(rank)))
            for k in kids:
                el.remove(k)
            for k in keep:
                el.append(k)


class Report:
    def __init__(self, path: str | Path):
        self.src = Path(path)
        self.doc = Document(str(path))
        body = self.doc.element.body
        children = list(body)
        first_h1 = next(i for i, el in enumerate(children) if el.tag == qn("w:p") and _style_id(el) == "1")
        breaks = [el for el in children[first_h1:-1] if el.tag == qn("w:p") and el.find(".//" + qn("w:sectPr")) is not None]
        self._sect_first = copy.deepcopy(breaks[0].find(".//" + qn("w:sectPr"))) if breaks else None
        later = breaks[1].find(".//" + qn("w:sectPr")) if len(breaks) > 1 else None
        self._sect_next = copy.deepcopy(later if later is not None else self._sect_first)
        if self._sect_next is not None:
            for n in self._sect_next.findall(qn("w:pgNumType")):
                n.attrib.pop(qn("w:start"), None)
        for el in children[first_h1:-1]:
            body.remove(el)
        self.ch = [0, 0, 0]
        self.fig_no = 0
        self.tab_no = 0
        self.eq_no = 0
        self.headings: list[tuple[int, str, str]] = []  # (level, number, text)
        self._started = False
        self._breaks = 0
        self.figures: list[str] = []
        self.tables: list[str] = []

    # ------------------------------------------------------------ front matter
    def _front(self):
        body = self.doc.element.body
        out = []
        for el in body:
            if el.tag == qn("w:p") and _style_id(el) == "1":
                break
            out.append(el)
        return out

    def cover(self, version: str, date: str, title: str | None = None, old_title: str | None = None):
        """Replace version/date (and optionally the document title) on the cover only."""
        for el in self._front():
            if el.tag != qn("w:p"):
                continue
            if "目录" == _text(el).strip():
                break
            for t in el.iter(qn("w:t")):
                if t.text:
                    t.text = re.sub(r"\b\d+\.\d+\.\d+\b", version, t.text)
                    t.text = re.sub(r"\b20\d\d-\d\d-\d\d\b", date, t.text)
                if title and old_title and t.text and old_title in t.text:
                    t.text = t.text.replace(old_title, title)

    def revision(self, reason: str, version: str, date: str, note: str, author: str = "北极星"):
        tbl = next(el for el in self._front() if el.tag == qn("w:tbl") and "修订原因" in _text(el))
        rows = tbl.findall(qn("w:tr"))
        last = rows[-1]
        new = copy.deepcopy(last)
        n = len(rows)  # header + n-1 data rows -> next index n
        values = [str(n), reason, version, author, date, note]
        for cell, value in zip(new.findall(qn("w:tc")), values):
            ts = list(cell.iter(qn("w:t")))
            if ts:
                ts[0].text = value
                for t in ts[1:]:
                    t.text = ""
        last.addnext(new)
        # Template cells use 1.5x line spacing; with an extra row the table no longer fits one page.
        for ppr in tbl.iter(qn("w:pPr")):
            for sp in ppr.findall(qn("w:spacing")):
                ppr.remove(sp)
            for sg in ppr.findall(qn("w:snapToGrid")):
                ppr.remove(sg)
            ppr.append(_el("w:snapToGrid", **{"w:val": 0}))
            ppr.append(_el("w:spacing", **{"w:before": 0, "w:after": 0, "w:line": 260, "w:lineRule": "auto"}))
        # The one-line note under the table overflows onto its own page once a row is added; drop it.
        nxt = tbl.getnext()
        if nxt is not None and nxt.tag == qn("w:p") and "修订" in _text(nxt) and nxt.find(".//" + qn("w:sectPr")) is None:
            nxt.getparent().remove(nxt)

    # ------------------------------------------------------------ body helpers
    def _para(self, style=BODY_STYLE, align=None, first_line=True):
        p = self.doc.add_paragraph(style=style)
        if align is not None:
            p.alignment = align
        if not first_line:
            p.paragraph_format.first_line_indent = Cm(0)
        return p

    @staticmethod
    def _runs(p, text, size=None, bold=False):
        for part in INLINE.split(text):
            if not part:
                continue
            if part.startswith("**") and part.endswith("**"):
                r = p.add_run(part[2:-2]); r.bold = True
            elif part.startswith("`") and part.endswith("`"):
                r = p.add_run(part[1:-1]); r.font.name = "Consolas"
                r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
            elif re.fullmatch(r"\[\d+(?:[-–,，]\s*\d+)*\]", part):
                r = p.add_run(part); r.font.superscript = True
            else:
                r = p.add_run(part)
            if bold:
                r.bold = True
            if size:
                r.font.size = Pt(size)

    def _chapter_break(self):
        sect = self._sect_first if not self._breaks else self._sect_next
        self._breaks += 1
        p = self.doc.add_paragraph(style=BODY_STYLE)
        p._p.get_or_add_pPr().append(copy.deepcopy(sect))

    def h1(self, text, numbered=True):
        if self._started:
            self._chapter_break()
        self._started = True
        p = self.doc.add_paragraph(style="Heading 1")
        if numbered:
            self.ch = [self.ch[0] + 1, 0, 0]
            self.fig_no = self.tab_no = self.eq_no = 0
            num = str(self.ch[0])
        else:
            num = ""
            numpr = _el("w:numPr"); numpr.append(_el("w:ilvl", **{"w:val": 0})); numpr.append(_el("w:numId", **{"w:val": 0}))
            p._p.get_or_add_pPr().append(numpr)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(text)
        self.headings.append((1, num, text))

    def h2(self, text):
        self.ch = [self.ch[0], self.ch[1] + 1, 0]
        self.doc.add_paragraph(style="Heading 2").add_run(text)
        self.headings.append((2, f"{self.ch[0]}.{self.ch[1]}", text))

    def h3(self, text):
        self.ch[2] += 1
        self.doc.add_paragraph(style="Heading 3").add_run(text)
        self.headings.append((3, f"{self.ch[0]}.{self.ch[1]}.{self.ch[2]}", text))

    def p(self, text):
        self._runs(self._para(), text)

    def ps(self, *texts):
        for t in texts:
            self.p(t)

    def items(self, items, style="（{i}）"):
        """Numbered paragraph items. Each item may be 'title：body' (title bolded)."""
        for i, item in enumerate(items, 1):
            p = self._para()
            prefix = style.format(i=i)
            m = re.match(r"^([^：:]{1,24})[：:](.+)$", item)
            if m:
                self._runs(p, prefix + "**" + m.group(1) + "**：" + m.group(2))
            else:
                self._runs(p, prefix + item)

    def bullets(self, items):
        self.items(items, style="● ")

    # ------------------------------------------------------------ figures & tables
    def _caption(self, label, text, keep_next=False):
        p = self.doc.add_paragraph(style="Caption")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf = p.paragraph_format
        pf.space_before = Pt(3); pf.space_after = Pt(6); pf.keep_with_next = keep_next
        r = p.add_run(f"{label}　{text}")
        r.font.size = Pt(10.5); r.italic = False
        return p

    def _next_fig(self):
        self.fig_no += 1
        return f"图 {self.ch[0]}-{self.fig_no}"

    def _next_tab(self):
        self.tab_no += 1
        return f"表 {self.ch[0]}-{self.tab_no}"

    def figure(self, path, caption, width_cm=14.0, note=None):
        label = self._next_fig()
        p = self._para(style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(6)
        p.add_run().add_picture(str(path), width=Cm(width_cm))
        self._caption(label, caption)
        if note:
            self.note(note)
        self.figures.append(f"{label}　{caption}")
        return label

    def placeholder(self, caption, description, height_cm=6.0, width_cm=14.0):
        """Dashed box reserved for a screenshot -- or the real image when shots.SHOTS maps this caption."""
        try:
            from shots import SHOTS
        except ImportError:
            SHOTS = {}
        if caption in SHOTS and Path(SHOTS[caption][0]).is_file():
            path, width, override, note = SHOTS[caption]
            return self.figure(path, override or caption, width_cm=width, note=note)
        label = self._next_fig()
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl = t._tbl
        borders = _el("w:tblBorders")
        for side in ("top", "left", "bottom", "right"):
            borders.append(_el(f"w:{side}", **{"w:val": "dashed", "w:sz": 8, "w:space": 0, "w:color": "8C8C8C"}))
        tbl.tblPr.append(borders)
        cell = t.cell(0, 0)
        cell.width = Cm(width_cm)
        tcpr = cell._tc.get_or_add_tcPr()
        tcpr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": "F4F4F2"}))
        tcpr.append(_el("w:vAlign", **{"w:val": "center"}))
        tr_pr = t.rows[0]._tr.get_or_add_trPr()
        tr_pr.append(_el("w:trHeight", **{"w:val": int(height_cm * 567), "w:hRule": "exact"}))
        cp = cell.paragraphs[0]
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cp.add_run("【截图占位】"); r.bold = True; r.font.size = Pt(11); r.font.color.rgb = RGBColor(0x52, 0x51, 0x4E)
        p2 = cell.add_paragraph(); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(description); r2.font.size = Pt(10); r2.font.color.rgb = RGBColor(0x52, 0x51, 0x4E)
        self._caption(label, caption + "（截图待补）")
        self.figures.append(f"{label}　{caption}")
        return label

    def table(self, caption, header, rows, widths=None, align=None, font_pt=10.5, note=None):
        """Three-line table (三线表), caption above."""
        label = self._next_tab()
        self._caption(label, caption, keep_next=True)
        ncol = len(header)
        widths = widths or [1] * ncol
        total = sum(widths)
        dxa = [int(TEXT_WIDTH_DXA * w / total) for w in widths]
        t = self.doc.add_table(rows=1 + len(rows), cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl = t._tbl
        tblpr = tbl.tblPr
        tblpr.append(_el("w:tblW", **{"w:w": sum(dxa), "w:type": "dxa"}))
        borders = _el("w:tblBorders")
        for side, sz in (("top", 12), ("bottom", 12), ("left", 0), ("right", 0), ("insideH", 0), ("insideV", 0)):
            borders.append(_el(f"w:{side}", **{"w:val": "single" if sz else "nil", "w:sz": sz or 0, "w:space": 0, "w:color": "000000"}))
        tblpr.append(borders)
        grid = tbl.find(qn("w:tblGrid"))
        for gc, w in zip(grid.findall(qn("w:gridCol")), dxa):
            gc.set(qn("w:w"), str(w))
        align = align or (["center"] * ncol)
        for ri, values in enumerate([header] + list(rows)):
            row = t.rows[ri]
            trpr = row._tr.get_or_add_trPr()
            trpr.append(_el("w:cantSplit"))
            if ri == 0:
                trpr.append(_el("w:tblHeader"))
            for ci, value in enumerate(values):
                cell = row.cells[ci]
                cell.width = Cm(dxa[ci] / 567)
                tcpr = cell._tc.get_or_add_tcPr()
                tcpr.append(_el("w:vAlign", **{"w:val": "center"}))
                if ri == 0:
                    b = _el("w:tcBorders"); b.append(_el("w:bottom", **{"w:val": "single", "w:sz": 6, "w:space": 0, "w:color": "000000"}))
                    tcpr.append(b)
                p = cell.paragraphs[0]
                pf = p.paragraph_format
                pf.first_line_indent = Cm(0); pf.space_before = Pt(2); pf.space_after = Pt(2); pf.line_spacing = 1.15
                a = "center" if ri == 0 else align[ci]
                p.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER, "left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT}[a]
                self._runs(p, str(value), size=font_pt, bold=(ri == 0))
        if note:
            self.note(note)
        else:
            spacer = self._para(style="Normal", first_line=False)
            spacer.paragraph_format.space_after = Pt(4)
        self.tables.append(f"{label}　{caption}")
        return label

    def kv_table(self, caption, pairs, widths=(1, 4)):
        """Two-column specification table (用例规约 etc.), left column bold."""
        return self.table(caption, ["项目", "内容"], [(f"**{k}**", v) for k, v in pairs], widths=list(widths), align=["center", "left"])

    def note(self, text):
        p = self._para(style="Normal", first_line=False)
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(text); r.font.size = Pt(9); r.font.color.rgb = RGBColor(0x52, 0x51, 0x4E)

    def equation(self, expr, where=None):
        """Centered formula with right-aligned (chapter-eq) number."""
        self.eq_no += 1
        p = self._para(style="Normal", first_line=False)
        ppr = p._p.get_or_add_pPr()
        tabs = _el("w:tabs")
        tabs.append(_el("w:tab", **{"w:val": "center", "w:pos": TEXT_WIDTH_DXA // 2}))
        tabs.append(_el("w:tab", **{"w:val": "right", "w:pos": TEXT_WIDTH_DXA}))
        ppr.append(tabs)
        p.paragraph_format.space_before = Pt(4); p.paragraph_format.space_after = Pt(4)
        p.add_run("\t")
        r = p.add_run(expr); r.font.name = "Cambria Math"; r.italic = True
        p.add_run(f"\t（{self.ch[0]}-{self.eq_no}）")
        if where:
            self.p(where)

    def references(self, refs, title="参考文献"):
        self.h1(title, numbered=False)
        for i, ref in enumerate(refs, 1):
            p = self._para(style="Normal", first_line=False)
            pf = p.paragraph_format
            pf.left_indent = Cm(0.9); pf.first_line_indent = Cm(-0.9); pf.space_after = Pt(3); pf.line_spacing = 1.25
            r = p.add_run(f"[{i}] {ref}"); r.font.size = Pt(10.5)

    # ------------------------------------------------------------ TOC
    def _toc_bounds(self):
        body = self.doc.element.body
        els = list(body)
        start = next(i for i, el in enumerate(els) if any("TOC \\o" in (t.text or "") for t in el.iter(qn("w:instrText"))))
        depth = 0
        for i in range(start, len(els)):
            for fc in els[i].iter(qn("w:fldChar")):
                typ = fc.get(qn("w:fldCharType"))
                depth += 1 if typ == "begin" else -1 if typ == "end" else 0
            if depth == 0:
                return els, start, i
        raise RuntimeError("unterminated TOC field")

    def _write_toc(self, pages: dict[int, int] | None):
        els, start, end = self._toc_bounds()
        anchor = els[start]
        template_ppr = {}
        for el in els[start:end + 1]:
            sid = _style_id(el)
            if sid in ("TOC1", "TOC2", "TOC3") and sid not in template_ppr:
                template_ppr[sid] = copy.deepcopy(el.find(qn("w:pPr")))
        new = []
        for idx, (level, num, text) in enumerate(self.headings):
            p = _el("w:p")
            ppr = copy.deepcopy(template_ppr.get(f"TOC{level}")) if template_ppr.get(f"TOC{level}") is not None else _el("w:pPr")
            for old in ppr.findall(qn("w:tabs")):
                ppr.remove(old)
            if ppr.find(qn("w:pStyle")) is None:
                ppr.insert(0, _el("w:pStyle", **{"w:val": f"TOC{level}"}))
            tabs = _el("w:tabs"); tabs.append(_el("w:tab", **{"w:val": "right", "w:leader": "dot", "w:pos": TEXT_WIDTH_DXA}))
            ppr.append(tabs)
            p.append(ppr)
            if idx == 0:
                for typ, instr in (("begin", None), (None, ' TOC \\o "1-3" \\h \\z \\u '), ("separate", None)):
                    r = _el("w:r")
                    if typ:
                        r.append(_el("w:fldChar", **{"w:fldCharType": typ}))
                    else:
                        it = _el("w:instrText"); it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve"); it.text = instr; r.append(it)
                    p.append(r)
            label = f"{num} {text}" if num else text
            for piece in (label, "\t", str(pages.get(idx, "")) if pages else ""):
                r = _el("w:r")
                if piece == "\t":
                    r.append(_el("w:tab"))
                else:
                    t = _el("w:t"); t.text = piece; t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve"); r.append(t)
                p.append(r)
            if idx == len(self.headings) - 1:
                r = _el("w:r"); r.append(_el("w:fldChar", **{"w:fldCharType": "end"})); p.append(r)
            new.append(p)
        for el in new:
            anchor.addprevious(el)
        for el in els[start:end + 1]:
            el.getparent().remove(el)
        # Ask Word to refresh fields (TOC) on open; LibreOffice-computed numbers are a good first guess.
        settings = self.doc.settings.element
        if settings.find(qn("w:updateFields")) is None:
            settings.append(_el("w:updateFields", **{"w:val": "true"}))

    def _page_numbers(self, docx_path: Path) -> dict[int, int]:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["python3", SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(docx_path)],
                           check=True, capture_output=True, timeout=300)
            pdf = Path(tmp) / (docx_path.stem + ".pdf")
            raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        pages = [re.sub(r"\s+", "", pg) for pg in raw.split("\f")]
        rev_page = next(i for i, pg in enumerate(pages) if "文档修订历史" in pg)
        first = re.sub(r"\s+", "", self.headings[0][2])
        body_start = next(i for i in range(rev_page + 1, len(pages)) if first in pages[i])
        result, cursor = {}, body_start
        for idx, (_, num, text) in enumerate(self.headings):
            key = re.sub(r"\s+", "", text)
            for i in range(cursor, len(pages)):
                if key in pages[i]:
                    result[idx] = i - body_start + 1
                    cursor = i
                    break
        return result

    def save(self, out: str | Path, fix_toc=True):
        out = Path(out)
        if self._started and self._sect_next is not None:
            pass  # last chapter uses the body-level sectPr
        self._write_toc(None)
        normalize_schema_order(self.doc.element.body)
        self.doc.save(str(out))
        if fix_toc:
            pages = self._page_numbers(out)
            self._write_toc(pages)
            normalize_schema_order(self.doc.element.body)
            self.doc.save(str(out))
        return out
