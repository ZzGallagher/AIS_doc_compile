from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
SOURCE_XLSX = ROOT / "output" / "50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx"
OUTPUT_DOCX = ROOT / "process" / "software_test_case_summary" / "intermediate" / "planned_test.docx"

# compact_reference_guide with a named landscape-table override.
TABLE_WIDTH_DXA = 14160
TABLE_INDENT_DXA = 120
COLUMN_WIDTHS_DXA = [1200, 6000, 1800, 1800, 3360]
HEADERS = ["用例序号", "测试用例名称", "来源需求类别", "验证层级", "验证方法"]


def set_run_font(run, size, bold=False, color=None):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "等线")
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_width(cell, width_dxa):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(width_dxa))
    tc_w.set(qn("w:type"), "dxa")


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = tc_pr.find(qn("w:tcMar"))
    if mar is None:
        mar = OxmlElement("w:tcMar")
        tc_pr.append(mar)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def mark_header_row(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_table_geometry(table):
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    tbl_w.set(qn("w:w"), str(TABLE_WIDTH_DXA))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(TABLE_INDENT_DXA))
    tbl_ind.set(qn("w:type"), "dxa")
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    grid = table._tbl.tblGrid
    for grid_col, width_dxa in zip(grid.gridCol_lst, COLUMN_WIDTHS_DXA):
        grid_col.set(qn("w:w"), str(width_dxa))


def write_cell(cell, text, width_dxa, *, header=False, centered=False):
    set_cell_width(cell, width_dxa)
    set_cell_margins(cell)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if centered else WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.1
    run = paragraph.add_run(str(text))
    set_run_font(run, 9 if header else 8.5, bold=header, color=(255, 255, 255) if header else None)
    if header:
        set_cell_shading(cell, "1F4E78")


def read_rows():
    workbook = load_workbook(SOURCE_XLSX, read_only=True, data_only=True)
    sheet = workbook["测试用例"]
    headers = [sheet.cell(4, col).value for col in range(1, 14)]
    index = {value: position + 1 for position, value in enumerate(headers)}
    selected = [
        index["用例序号"],
        index["测试用例名称"],
        index["来源需求类别"],
        index["验证层级"],
        index["验证方法"],
    ]
    values = []
    for row in sheet.iter_rows(min_row=5, values_only=True):
        if row[selected[0] - 1] is None:
            continue
        values.append([row[col - 1] if row[col - 1] is not None else "" for col in selected])
    workbook.close()
    return values


def build_document(rows):
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Inches(11)
    section.page_height = Inches(8.5)
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)
    section.left_margin = Inches(0.5)
    section.right_margin = Inches(0.5)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "等线")
    normal.font.size = Pt(8.5)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.1

    table = doc.add_table(rows=1, cols=len(HEADERS))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    table.style = "Table Grid"
    set_table_geometry(table)

    header = table.rows[0]
    mark_header_row(header)
    for cell, text, width in zip(header.cells, HEADERS, COLUMN_WIDTHS_DXA):
        write_cell(cell, text, width, header=True, centered=True)

    for values in rows:
        row = table.add_row()
        prevent_row_split(row)
        for index, (cell, value, width) in enumerate(zip(row.cells, values, COLUMN_WIDTHS_DXA)):
            write_cell(cell, value, width, centered=index in (0, 2, 3))

    OUTPUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT_DOCX)


if __name__ == "__main__":
    values = read_rows()
    if len(values) != 98:
        raise RuntimeError(f"Expected 98 test cases from source workbook, found {len(values)}")
    build_document(values)
    print(f"created={OUTPUT_DOCX}")
    print(f"rows={len(values)}")
