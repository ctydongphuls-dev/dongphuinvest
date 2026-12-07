#!/usr/bin/env python3
"""Dựng văn bản hành chính (.docx) theo thể thức Nghị định 30/2020/NĐ-CP,
bám theo cách trình bày của Báo cáo số 642/BC-TCTLN (Lạng Sơn, 30/11/2026).

Cách dùng:
    python3 make_docx.py spec.json output.docx

spec.json — xem examples/bao_cao_mau.json. Chữ trong "text" hỗ trợ
**đậm** và *nghiêng* (không lồng nhau).
"""
import json
import re
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt

FONT = "Times New Roman"
BODY_PT = 14
INDENT = Cm(1.27)

CENTER = WD_ALIGN_PARAGRAPH.CENTER
JUSTIFY = WD_ALIGN_PARAGRAPH.JUSTIFY
LEFT = WD_ALIGN_PARAGRAPH.LEFT


# ---------- helpers ----------
def set_font(run, size, bold=None, italic=None):
    run.font.name = FONT
    run.font.size = Pt(size)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), FONT)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def fmt(p, align=JUSTIFY, indent=True, before=0, after=6, line=None):
    pf = p.paragraph_format
    p.alignment = align
    pf.first_line_indent = INDENT if indent else None
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line:
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(line)
    else:
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pf.widow_control = True


INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*)")


def add_rich(p, text, size, bold=False, italic=False):
    for part in INLINE.split(text):
        if not part:
            continue
        b, i = bold, italic
        if part.startswith("**") and part.endswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("*") and part.endswith("*"):
            part, i = part[1:-1], True
        set_font(p.add_run(part), size, b, i)


def para(container, text="", size=BODY_PT, align=JUSTIFY, indent=True,
         bold=False, italic=False, before=0, after=6, line=None):
    p = container.add_paragraph()
    fmt(p, align, indent, before, after, line)
    if text:
        add_rich(p, text, size, bold, italic)
    return p


def rule(container, length_cm, width_cm, after=6):
    """Một đoạn chỉ có đường kẻ liền, canh giữa, dài length_cm."""
    p = container.add_paragraph()
    fmt(p, CENTER, False, 0, after, line=6)
    ppr = p._p.get_or_add_pPr()
    # thụt hai bên để đường kẻ chỉ dài length_cm
    side = max((width_cm - length_cm) / 2, 0)
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), str(int(Cm(side).twips)))
    ind.set(qn("w:right"), str(int(Cm(side).twips)))
    ppr.append(ind)
    pbdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    top.set(qn("w:val"), "single")
    top.set(qn("w:sz"), "6")
    top.set(qn("w:space"), "1")
    top.set(qn("w:color"), "000000")
    pbdr.append(top)
    ppr.append(pbdr)
    return p


def no_borders(table):
    tbl = table._tbl
    tblpr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{e}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblpr.append(borders)


def all_borders(table):
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{e}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tblpr.append(borders)


def set_col_widths(table, widths_cm):
    """Độ rộng cột cố định (Word và LibreOffice đều tôn trọng)."""
    table.autofit = False
    tbl = table._tbl
    tblpr = tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)
    tblw = tblpr.find(qn("w:tblW"))
    if tblw is None:
        tblw = OxmlElement("w:tblW")
        tblpr.append(tblw)
    tblw.set(qn("w:w"), str(int(Cm(sum(widths_cm)).twips)))
    tblw.set(qn("w:type"), "dxa")
    grid = tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_cm):
        gc.set(qn("w:w"), str(int(Cm(w).twips)))
    for row in table.rows:
        for idx, w in enumerate(widths_cm):
            row.cells[idx].width = Cm(w)


def clear_cell(cell):
    cell.paragraphs[0]._p.getparent().remove(cell.paragraphs[0]._p)


def page_number_header(section):
    section.different_first_page_header_footer = True
    hdr = section.header
    p = hdr.paragraphs[0]
    p.alignment = CENTER
    run = p.add_run()
    set_font(run, 13)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


# ---------- dựng văn bản ----------
def build(spec, out):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(20)
    sec.left_margin = Mm(30)
    sec.right_margin = Mm(20)
    sec.header_distance = Mm(10)
    page_number_header(sec)
    text_w = 21.0 - 3.0 - 2.0  # cm

    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(BODY_PT)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    # 1-2. Quốc hiệu, tiêu ngữ + tên cơ quan, số ký hiệu, địa danh ngày tháng
    t = doc.add_table(rows=2, cols=2)
    no_borders(t)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    lw, rw = 6.3, text_w - 6.3 + 0.8
    set_col_widths(t, [lw, rw])
    L, R = t.cell(0, 0), t.cell(0, 1)
    for c in (L, R):
        clear_cell(c)
    if spec.get("co_quan_chu_quan"):
        para(L, spec["co_quan_chu_quan"].upper(), 13, CENTER, False, after=0)
    for i, line in enumerate(spec["co_quan_ban_hanh"]):
        para(L, line.upper(), 13, CENTER, False, bold=True, after=0)
    rule(L, 2.0, lw, after=0)
    para(R, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", 13, CENTER, False, bold=True, after=0)
    para(R, "Độc lập - Tự do - Hạnh phúc", 14, CENTER, False, bold=True, after=0)
    rule(R, 6.0, rw, after=0)
    L2, R2 = t.cell(1, 0), t.cell(1, 1)
    for c in (L2, R2):
        clear_cell(c)
    para(L2, spec["so_ky_hieu"], 13, CENTER, False, before=6, after=0)
    if spec.get("trich_yeu_cong_van"):  # công văn: trích yếu dưới số, cỡ 12-13
        para(L2, spec["trich_yeu_cong_van"], 12, CENTER, False, after=0)
    para(R2, spec["dia_danh_ngay"], 14, CENTER, False, italic=True, before=6, after=0)

    # 3. Tên loại + trích yếu
    if spec.get("ten_loai"):
        para(doc, spec["ten_loai"].upper(), 14, CENTER, False, bold=True, before=24, after=0)
        para(doc, spec["trich_yeu"], 14, CENTER, False, bold=True, after=0)
        rule(doc, 3.5, text_w, after=12)
    else:
        para(doc, "", after=12)

    if spec.get("kinh_gui"):
        para(doc, "Kính gửi: " + spec["kinh_gui"], 14, CENTER, False, after=12)

    # 4. Nội dung
    for b in spec["noi_dung"]:
        k = b.get("type", "p")
        tx = b.get("text", "")
        if k == "p":
            para(doc, tx)
        elif k == "h1":  # I. II. III. — đậm, in hoa
            para(doc, tx.upper(), bold=True, before=6)
        elif k == "h2":  # 1. 2. 3. — đậm
            para(doc, tx, bold=True)
        elif k == "h3":  # a) b) c) — đậm nghiêng
            para(doc, tx, bold=True, italic=True)
        elif k == "dash":  # - gạch đầu dòng
            para(doc, "- " + tx)
        elif k == "plus":  # + ý nhỏ
            para(doc, "+ " + tx)
        elif k == "note":  # chú thích nguồn số liệu
            para(doc, tx, 12, italic=True)
        elif k == "caption":
            para(doc, tx, 13, CENTER, False, bold=True, before=6, after=3)
        elif k == "table":
            rows = b["rows"]
            tb = doc.add_table(rows=len(rows), cols=len(rows[0]))
            all_borders(tb)
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            n = len(rows[0])
            set_col_widths(tb, b.get("widths_cm") or [text_w / n] * n)
            last_bold = b.get("total_row", False)
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    cell = tb.cell(r, c)
                    clear_cell(cell)
                    is_head = r == 0
                    is_total = last_bold and r == len(rows) - 1
                    para(cell, str(val), 12, CENTER if (is_head or c > 0) else LEFT,
                         False, bold=is_head or is_total, before=2, after=2)
            para(doc, "", after=0)
        else:
            raise ValueError(f"Loại khối không hỗ trợ: {k}")

    if spec.get("cau_ket"):
        para(doc, spec["cau_ket"])

    # 5. Nơi nhận + chữ ký
    t = doc.add_table(rows=1, cols=2)
    no_borders(t)
    set_col_widths(t, [7.5, text_w - 7.5 + 0.8])
    L, R = t.cell(0, 0), t.cell(0, 1)
    for c in (L, R):
        clear_cell(c)
    para(L, "Nơi nhận:", 12, LEFT, False, bold=True, italic=True, before=6, after=0)
    for item in spec.get("noi_nhan", []):
        para(L, "- " + item, 11, LEFT, False, after=0)
    ky = spec.get("ky", {})
    first = True
    for line in ky.get("quyen_han_chuc_vu", ["THỦ TRƯỞNG CƠ QUAN"]):
        para(R, line.upper(), 13, CENTER, False, bold=True, before=6 if first else 0, after=0)
        first = False
    if ky.get("ghi_chu"):
        para(R, ky["ghi_chu"], 13, CENTER, False, italic=True, after=0)
    for _ in range(4):
        para(R, "", 13, CENTER, False, after=0)
    para(R, ky.get("ho_ten", ""), 14, CENTER, False, bold=True, after=0)

    doc.save(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        build(json.load(f), sys.argv[2])
    print("Đã tạo", sys.argv[2])
