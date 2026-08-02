from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "output" / "50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx"
TARGET = ROOT / "config" / "planned_test.md"
SHEET_NAME = "测试用例"
HEADERS = ["用例序号", "测试用例名称", "来源需求类别", "验证层级", "验证方法"]


def escape_markdown_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")


def main() -> None:
    if not SOURCE.exists():
        raise FileNotFoundError(f"Source workbook not found: {SOURCE}")

    workbook = load_workbook(SOURCE, read_only=True, data_only=False)
    try:
        worksheet = workbook[SHEET_NAME]
        source_headers = [cell.value for cell in next(worksheet.iter_rows(min_row=4, max_row=4))]
        column_index = {name: source_headers.index(name) for name in HEADERS}

        rows = []
        for values in worksheet.iter_rows(min_row=5, values_only=True):
            if values[column_index["用例序号"]] is None:
                continue
            rows.append([escape_markdown_cell(values[column_index[name]]) for name in HEADERS])
    finally:
        workbook.close()

    if len(rows) != 98:
        raise ValueError(f"Expected 98 test-case rows, got {len(rows)}")

    lines = [
        "| " + " | ".join(f"**{header}**" for header in HEADERS) + " |",
        "| " + " | ".join("---" for _ in HEADERS) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"created={TARGET} rows={len(rows)}")


if __name__ == "__main__":
    main()
