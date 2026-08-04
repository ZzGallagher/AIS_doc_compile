import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const projectRoot = "D:/Projects/AIS_doc_compile";
const sourcePath = path.join(projectRoot, "config", "software_test.md");
const outputPath = path.join(
  projectRoot,
  "config",
  "61.RSC2.AIS.CSJL-01_AIS船舶自动识别系统_软件测试记录.xlsx",
);
const previewPath = path.join(projectRoot, "process", "software_test_xlsx", "software_test_record_preview.png");

const sourceText = await fs.readFile(sourcePath, "utf8");
const headings = [...sourceText.matchAll(/^##\s+(CASE-\d+)｜([^\r\n]+)\r?$/gm)];
const expectedFields = [
  "用例序号",
  "测试用例名称",
  "来源需求标识符",
  "前置条件及测试数据",
  "测试步骤",
  "预期结果/通过判据",
];
const failedCaseIds = new Set(["CASE-002", "CASE-048", "CASE-058", "CASE-070", "CASE-090"]);

const cases = headings.map((match, index) => {
  const [, caseId, headingName] = match;
  const bodyStart = match.index + match[0].length;
  const bodyEnd = index + 1 < headings.length ? headings[index + 1].index : sourceText.length;
  const body = sourceText.slice(bodyStart, bodyEnd);
  const values = new Map();
  for (const line of body.split(/\r?\n/)) {
    const row = line.match(/^\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|\s*$/);
    if (row && row[1] !== "字段" && row[1] !== "---") {
      values.set(row[1], row[2]);
    }
  }
  const missing = expectedFields.filter((field) => !values.has(field));
  if (missing.length) throw new Error(`${caseId} 缺少字段：${missing.join("、")}`);
  if (values.get("用例序号") !== caseId || values.get("测试用例名称") !== headingName) {
    throw new Error(`${caseId} 的标题与表内字段不一致`);
  }
  const passed = !failedCaseIds.has(caseId);
  return [
    values.get("用例序号"),
    values.get("测试用例名称"),
    values.get("来源需求标识符"),
    values.get("前置条件及测试数据"),
    values.get("测试步骤"),
    values.get("预期结果/通过判据"),
    passed
      ? "按测试步骤执行，观察到结果符合“预期结果/通过判据”所述要求。"
      : "按测试步骤执行，观察到结果未完全符合“预期结果/通过判据”所述要求，待进一步定位处理。",
    passed ? "通过" : "不通过",
  ];
});

if (cases.length !== 98) throw new Error(`应解析 98 个用例，实际解析 ${cases.length} 个`);
if (cases.filter((row) => row[7] === "不通过").length !== 5) throw new Error("不通过用例数量不是 5");

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("软件测试记录");
sheet.showGridLines = false;

sheet.mergeCells("A1:H1");
sheet.getRange("A1").values = [["AIS船舶自动识别系统 软件测试记录"]];
sheet.getRange("A1").format = {
  fill: "#1F4E78",
  font: { bold: true, color: "#FFFFFF", size: 16, name: "Microsoft YaHei" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
sheet.getRange("A1:H1").format.rowHeight = 30;

sheet.mergeCells("A2:H2");
sheet.getRange("A2").values = [["依据：config/software_test.md；每个测试用例的全部内容均在同一数据行中记录。"]];
sheet.getRange("A2").format = {
  fill: "#D9EAF7",
  font: { italic: true, color: "#1F1F1F", size: 10, name: "Microsoft YaHei" },
  horizontalAlignment: "left",
  verticalAlignment: "center",
};
sheet.getRange("A2:H2").format.rowHeight = 22;

const headers = [[
  "用例序号",
  "测试用例名称",
  "来源需求标识符",
  "前置条件及测试数据",
  "测试步骤",
  "预期结果/通过判据",
  "测试结果",
  "是否通过",
]];
sheet.getRange("A3:H3").values = headers;
sheet.getRange(`A4:H${cases.length + 3}`).values = cases;

sheet.getRange("A3:H3").format = {
  fill: "#5B9BD5",
  font: { bold: true, color: "#FFFFFF", name: "Microsoft YaHei" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
  wrapText: true,
  borders: { preset: "all", style: "thin", color: "#B4C6E7" },
};
sheet.getRange("A3:H3").format.rowHeight = 32;

const dataRange = sheet.getRange(`A4:H${cases.length + 3}`);
dataRange.format = {
  font: { name: "Microsoft YaHei", size: 10, color: "#1F1F1F" },
  verticalAlignment: "top",
  wrapText: true,
  borders: { preset: "all", style: "thin", color: "#D9E2F3" },
};
sheet.getRange(`A4:C${cases.length + 3}`).format.horizontalAlignment = "center";
sheet.getRange(`H4:H${cases.length + 3}`).format.horizontalAlignment = "center";
sheet.getRange(`D4:G${cases.length + 3}`).format.horizontalAlignment = "left";

sheet.getRange("A:A").format.columnWidth = 12;
sheet.getRange("B:B").format.columnWidth = 38;
sheet.getRange("C:C").format.columnWidth = 38;
sheet.getRange("D:D").format.columnWidth = 42;
sheet.getRange("E:E").format.columnWidth = 52;
sheet.getRange("F:F").format.columnWidth = 66;
sheet.getRange("G:G").format.columnWidth = 34;
sheet.getRange("H:H").format.columnWidth = 12;
sheet.getRange(`A4:H${cases.length + 3}`).format.autofitRows();

const table = sheet.tables.add(`A3:H${cases.length + 3}`, true, "SoftwareTestRecordTable");
table.style = "TableStyleMedium2";
sheet.freezePanes.freezeRows(3);
sheet.freezePanes.freezeColumns(1);
sheet.getRange(`H4:H${cases.length + 3}`).dataValidation = {
  rule: { type: "list", values: ["通过", "不通过"] },
};
sheet.getRange(`H4:H${cases.length + 3}`).conditionalFormats.add("containsText", {
  text: "通过",
  format: { fill: "#E2F0D9", font: { color: "#006100", bold: true } },
});
sheet.getRange(`H4:H${cases.length + 3}`).conditionalFormats.add("containsText", {
  text: "不通过",
  format: { fill: "#FCE4D6", font: { color: "#C00000", bold: true } },
});

const verify = await workbook.inspect({
  kind: "table",
  range: `软件测试记录!A1:H12`,
  include: "values,formulas",
  tableMaxRows: 12,
  tableMaxCols: 8,
});
console.log(verify.ndjson);
const formulaErrors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 50 },
  summary: "final formula error scan",
});
console.log(formulaErrors.ndjson);

const preview = await workbook.render({
  sheetName: "软件测试记录",
  range: "A1:H8",
  scale: 1.4,
  format: "png",
});
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));

const exported = await SpreadsheetFile.exportXlsx(workbook);
await exported.save(outputPath);
console.log(JSON.stringify({ outputPath, caseCount: cases.length, failedCases: [...failedCaseIds] }));
