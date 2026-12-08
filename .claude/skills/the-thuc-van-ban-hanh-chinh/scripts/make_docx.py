#!/usr/bin/env python3
"""Dựng văn bản hành chính (.docx) theo thể thức Nghị định 30/2020/NĐ-CP,
bám theo mẫu của Ban Quản lý Khu KTCK Đồng Đăng - Lạng Sơn
(Báo cáo T12.26 tình hình thực hiện các dự án quan trọng; Báo cáo 642/BC-TCTLN).

Cách dùng:
    python3 make_docx.py spec.json output.docx

spec.json — xem examples/bao_cao_mau.json (báo cáo) và examples/tham_luan_mau.json
(bài phát biểu, tham luận). Trong "text":
    **đậm**, *nghiêng*, ***đậm nghiêng*** và [^1] (số chú thích nguồn, in trên dòng).
Nội dung chú thích ghi trong "nguon" (danh sách) và in ở CUỐI văn bản.
"""
import json
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt

FONT = "Times New Roman"
BODY_PT = 14
INDENT = Cm(1.27)          # thụt dòng đầu 36 pt
LINE = 1.1                 # giãn dòng nội dung (multiple 1.1)
BEFORE = 6                 # cách đoạn trước 6 pt, sau 0 pt
TEXT_W = 21.0 - 3.0 - 2.0  # cm: A4 trừ lề trái 30, phải 20 mm

CENTER = WD_ALIGN_PARAGRAPH.CENTER
JUSTIFY = WD_ALIGN_PARAGRAPH.JUSTIFY
LEFT = WD_ALIGN_PARAGRAPH.LEFT


# ---------- định dạng chữ, đoạn ----------
def set_font(run, size, bold=None, italic=None, sup=False):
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
    if sup:
        run.font.superscript = True


def fmt(p, align=JUSTIFY, indent=True, before=BEFORE, after=0, line=LINE):
    pf = p.paragraph_format
    p.alignment = align
    pf.first_line_indent = INDENT if indent else None
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line is None:
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    elif isinstance(line, Pt):
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = line
    else:
        pf.line_spacing = line
    pf.widow_control = True


INLINE = re.compile(r"(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|\*[^*]+\*|\[\^\d+\])")


def add_rich(p, text, size, bold=False, italic=False):
    for part in INLINE.split(text):
        if not part:
            continue
        b, i, sup = bold, italic, False
        if part.startswith("***"):
            part, b, i = part[3:-3], True, True
        elif part.startswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("*"):
            part, i = part[1:-1], True
        elif part.startswith("[^"):
            part, sup = part[2:-1], True
        set_font(p.add_run(part), size, b, i, sup)


def para(container, text="", size=BODY_PT, align=JUSTIFY, indent=True,
         bold=False, italic=False, before=BEFORE, after=0, line=LINE):
    p = container.add_paragraph()
    fmt(p, align, indent, before, after, line)
    if text:
        add_rich(p, text, size, bold, italic)
    return p


def rule(container, length_cm, width_cm, align="center", after=0):
    """Đoạn chỉ có đường kẻ liền dài length_cm (dưới tên cơ quan, tiêu ngữ, trích yếu)."""
    p = container.add_paragraph()
    fmt(p, LEFT, False, 0, after, Pt(4))
    ppr = p._p.get_or_add_pPr()
    left = (width_cm - length_cm) / 2 if align == "center" else 0
    right = width_cm - length_cm - left
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), str(int(Cm(max(left, 0)).twips)))
    ind.set(qn("w:right"), str(int(Cm(max(right, 0)).twips)))
    ppr.append(ind)
    pbdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    for k, v in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", "000000")):
        top.set(qn(f"w:{k}"), v)
    pbdr.append(top)
    ppr.append(pbdr)
    return p


# ---------- bảng ----------
def borders(table, val):
    tblpr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{e}")
        el.set(qn("w:val"), val)
        if val != "nil":
            el.set(qn("w:sz"), "4")
            el.set(qn("w:color"), "000000")
        b.append(el)
    tblpr.append(b)


def set_col_widths(table, widths_cm):
    """Độ rộng cột cố định (Word và LibreOffice đều tôn trọng)."""
    table.autofit = False
    tblpr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)
    tblw = tblpr.find(qn("w:tblW"))
    if tblw is None:
        tblw = OxmlElement("w:tblW")
        tblpr.append(tblw)
    tblw.set(qn("w:w"), str(int(Cm(sum(widths_cm)).twips)))
    tblw.set(qn("w:type"), "dxa")
    for gc, w in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), widths_cm):
        gc.set(qn("w:w"), str(int(Cm(w).twips)))
    for row in table.rows:
        for idx, w in enumerate(widths_cm):
            row.cells[idx].width = Cm(w)


def cells(table, r):
    out = []
    for c in table.rows[r].cells:
        c.paragraphs[0]._p.getparent().remove(c.paragraphs[0]._p)
        out.append(c)
    return out


def page_number_header(section):
    """Số trang giữa lề trên, cỡ 13, không hiện ở trang 1."""
    section.different_first_page_header_footer = True
    p = section.header.paragraphs[0]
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


# ---------- các phần của văn bản ----------
def header_block(doc, spec):
    """Tên cơ quan | Quốc hiệu, tiêu ngữ; Số ký hiệu | Địa danh, ngày tháng."""
    t = doc.add_table(rows=2, cols=2)
    borders(t, "nil")
    lw, rw = 7.0, 10.0
    set_col_widths(t, [lw, rw])
    L, R = cells(t, 0)
    hp = dict(align=CENTER, indent=False, before=0, line=None)
    if spec.get("co_quan_chu_quan"):
        para(L, spec["co_quan_chu_quan"].upper(), 13, **hp)
    for line in spec["co_quan_ban_hanh"]:
        para(L, line.upper(), 13, bold=True, **hp)
    rule(L, 2.0, lw)
    para(R, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", 13, bold=True, **hp)
    para(R, "Độc lập - Tự do - Hạnh phúc", 14, bold=True, **hp)
    rule(R, 5.7, rw)
    L2, R2 = cells(t, 1)
    para(L2, spec.get("so_ky_hieu", "Số:          /"), 13, align=CENTER, indent=False, before=6, line=None)
    if spec.get("trich_yeu_cong_van"):  # công văn: "V/v ..." dưới số, cỡ 12
        para(L2, spec["trich_yeu_cong_van"], 12, align=CENTER, indent=False, before=0, line=None)
    para(R2, spec["dia_danh_ngay"], 13, align=CENTER, indent=False, italic=True, before=6, line=None)


def title_block(doc, spec):
    if spec.get("ten_loai"):
        para(doc, spec["ten_loai"].upper(), 14, CENTER, False, bold=True, before=18)
    if spec.get("trich_yeu"):
        para(doc, spec["trich_yeu"], 14, CENTER, False, bold=True, before=0)
    if spec.get("phu_de"):  # vd. (Tham luận của ... tại ...)
        para(doc, spec["phu_de"], 14, CENTER, False, italic=True, before=0)
    rule(doc, 3.0, TEXT_W, after=6)
    if spec.get("kinh_gui"):
        para(doc, "Kính gửi: " + spec["kinh_gui"], 14, CENTER, False, before=6, after=12)


def body(doc, blocks):
    for b in blocks:
        k, tx = b.get("type", "p"), b.get("text", "")
        if k == "p":
            para(doc, tx)
        elif k == "h1":                       # I. II. — IN HOA, đậm
            para(doc, tx.upper(), bold=True)
        elif k == "h2":                       # 1. 2. — đậm
            para(doc, tx, bold=True)
        elif k == "h3":                       # a) b) — đậm nghiêng
            para(doc, tx, bold=True, italic=True)
        elif k == "dash":
            para(doc, "- " + tx)
        elif k == "plus":
            para(doc, "+ " + tx)
        elif k == "center":                   # dòng căn giữa (vd. "Xin trân trọng cảm ơn!")
            para(doc, tx, align=CENTER, indent=False)
        elif k == "caption":                  # tên bảng
            para(doc, tx, 13, CENTER, False, bold=True, before=6)
        elif k == "table":
            rows = b["rows"]
            n = len(rows[0])
            tb = doc.add_table(rows=len(rows), cols=n)
            borders(tb, "single")
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_col_widths(tb, b.get("widths_cm") or [TEXT_W / n] * n)
            for r, row in enumerate(rows):
                bold_row = r == 0 or (b.get("total_row") and r == len(rows) - 1)
                for c, (cell, val) in enumerate(zip(cells(tb, r), row)):
                    para(cell, str(val), 12, CENTER if (r == 0 or c > 0) else LEFT,
                         False, bold=bold_row, before=2, after=2, line=None)
        else:
            raise ValueError(f"Loại khối không hỗ trợ: {k}")


def sign_block(doc, spec):
    nn, ky = spec.get("noi_nhan"), spec.get("ky")
    if not (nn or ky):
        return
    t = doc.add_table(rows=1, cols=2)
    borders(t, "nil")
    set_col_widths(t, [10.0, 6.5])
    L, R = cells(t, 0)
    if nn:
        para(L, "Nơi nhận:", 12, LEFT, False, bold=True, italic=True, before=12, line=None)
        for item in nn:
            para(L, "- " + item, 11, JUSTIFY, False, before=0, line=None)
    else:
        para(L, "", 12, before=0, line=None)
    ky = ky or {}
    for i, line in enumerate(ky.get("quyen_han_chuc_vu", [])):
        para(R, line.upper(), 13, CENTER, False, bold=True, before=12 if i == 0 else 0, line=None)
    for _ in range(4):
        para(R, "", 13, CENTER, False, before=0, line=None)
    para(R, ky.get("ho_ten", ""), 14, CENTER, False, bold=True, before=0, line=None)


def sources_block(doc, nguon):
    """Chú thích nguồn: ở CUỐI văn bản, sau phần ký; cỡ 10, số chú thích in trên dòng."""
    if not nguon:
        return
    para(doc, "", 10, before=12, line=None)
    rule(doc, 5.0, TEXT_W, align="left")
    for i, src in enumerate(nguon, 1):
        p = para(doc, "", 10, JUSTIFY, True, before=0, line=None)
        set_font(p.add_run(str(i)), 10, sup=True)
        add_rich(p, ". " + src, 10)


# ---------- dựng văn bản ----------
def build(spec, out):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(20)
    sec.left_margin, sec.right_margin = Mm(30), Mm(20)
    sec.header_distance = Mm(10)
    page_number_header(sec)
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(BODY_PT)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    if spec.get("quoc_hieu", True):
        header_block(doc, spec)
    title_block(doc, spec)
    body(doc, spec["noi_dung"])
    if spec.get("cau_ket"):
        para(doc, spec["cau_ket"])
    sign_block(doc, spec)
    sources_block(doc, spec.get("nguon"))
    doc.save(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        build(json.load(f), sys.argv[2])
    print("Đã tạo", sys.argv[2])
