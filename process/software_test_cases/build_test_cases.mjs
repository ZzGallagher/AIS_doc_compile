import fs from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = process.cwd();
const registryPath = path.join(root, "config", "traceability", "registry.jsonl");
const outputPath = path.join(root, "output", "50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx");

const rows = (await fs.readFile(registryPath, "utf8"))
  .split(/\r?\n/)
  .filter(Boolean)
  .map((line) => JSON.parse(line));
const requirements = rows
  .filter((record) => record.record_type === "object" && record.object_type === "REQ" && record.status === "active")
  .filter((record) => ["RSC2.AIS.SRS", "RSC2.AIS.IRS"].includes(record.source?.document_code))
  .sort((a, b) => `${a.source.document_code}-${a.name}`.localeCompare(`${b.source.document_code}-${b.name}`, "en"));

function sourceFile(req) {
  return req.source?.document_code === "RSC2.AIS.SRS"
    ? "config/SRS_requirements.md"
    : "config/IRS_requirements.md";
}

function sourceDocumentName(req) {
  return req.source?.document_code === "RSC2.AIS.SRS"
    ? "软件需求规格说明（SRS）"
    : "接口需求规格说明（IRS）";
}

function sourceRequirementCategory(req) {
  if (req.source?.document_code === "RSC2.AIS.IRS") return "接口需求";
  const locator = req.source?.locator ?? "";
  if (locator.includes("性能")) return "性能需求";
  if (locator.includes("可靠性")) return "可靠性需求";
  if (locator.includes("安全性")) return "安全性需求";
  if (locator.includes("保障性")) return "保障性需求";
  if (locator.includes("测试性")) return "测试性需求";
  if (locator.includes("维修性")) return "维修性需求";
  if (locator.includes("环境适应性")) return "环境适应性需求";
  if (locator.includes("保密性")) return "保密性需求";
  if (locator.includes("接口")) return "接口需求";
  if (locator.includes("内部数据")) return "数据需求";
  if (locator.includes("适应性")) return "适应性需求";
  return "功能需求";
}

const sourceCounts = new Map();
for (const req of requirements) {
  const sourcePath = sourceFile(req);
  sourceCounts.set(sourcePath, (sourceCounts.get(sourcePath) ?? 0) + 1);
}

function routeRequirement(req) {
  const sourcePath = req.source?.path ?? "";
  const category = req.category ?? "";
  if (category === "IF" || sourcePath.includes("interface") || sourcePath.includes("IRS_")) {
    return { level: "接口测试", method: "接口功能/数据一致性验证" };
  }
  if (category === "PER" || sourcePath.includes("performance")) {
    return { level: "性能测试", method: "性能测量或性能检查" };
  }
  if (category === "ENV") {
    return { level: "环境相关验证", method: "环境试验前后功能/性能检查" };
  }
  if (["DEL", "SVC", "SCH", "ACC"].includes(category)) {
    return { level: "系统/项目验证", method: "文件、实物或验收审查" };
  }
  if (category === "PHY") {
    return { level: "系统验证", method: "实物配置与系统功能检查" };
  }
  if (category === "QUAL" || sourcePath.includes("six_dimension")) {
    return { level: "软件质量验证", method: "质量特性检查或审查" };
  }
  if (category === "FUN" || category === "SW" || category === "GEN") {
    return { level: "软件/系统功能测试", method: "功能测试或集成检查" };
  }
  return { level: "待确认", method: "按受控需求确定验证方法" };
}

function sourceExists(relativePath) {
  return fs.access(path.join(root, relativePath)).then(() => "存在").catch(() => "缺失");
}

const sourceRows = await Promise.all(
  [...sourceCounts.entries()].sort(([a], [b]) => a.localeCompare(b, "zh-CN")).map(async ([sourcePath, count]) => [
    sourcePath,
    count,
    await sourceExists(sourcePath),
  ]),
);
const missingSourceCount = sourceRows.filter((row) => row[2] === "缺失").reduce((sum, row) => sum + row[1], 0);

const wb = Workbook.create();
const info = wb.worksheets.add("说明");
const cases = wb.worksheets.add("测试用例");
const coverage = wb.worksheets.add("需求覆盖");
const sources = wb.worksheets.add("来源统计");

for (const sheet of [info, cases, coverage, sources]) sheet.showGridLines = false;

const navy = "#1F4E78";
const blue = "#D9EAF7";
const paleBlue = "#EAF3F8";
const green = "#E2F0D9";
const amber = "#FFF2CC";
const red = "#FCE4D6";
const gray = "#F2F2F2";
const border = { preset: "all", style: "thin", color: "#D9E2F3" };
const titleFormat = { fill: navy, font: { bold: true, color: "#FFFFFF", size: 16 }, horizontalAlignment: "center", verticalAlignment: "center" };
const headerFormat = { fill: navy, font: { bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true, borders: border };
const bodyFormat = { verticalAlignment: "top", wrapText: true, borders: border };

// 说明页
info.mergeCells("A1:H1");
info.getRange("A1").values = [["AIS 船舶自动识别系统软件测试用例"]];
info.getRange("A1:H1").format = titleFormat;
info.getRange("A1:H1").format.rowHeight = 30;
info.getRange("A3:B9").values = [
  ["项目", "AIS 船舶自动识别系统"],
  ["文档", "50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例"],
  ["需求来源", "软件需求规格说明（SRS）和接口需求规格说明（IRS）中的活动需求标识符"],
  ["生成原则", "每条 SRS/IRS 需求至少对应一条验证用例；用例来源仅使用 SRS/IRS 需求标识符，预期结果保留需求原文。"],
  ["追踪关系", "需求 → 测试用例（verified_by）；执行后应补充 测试用例 → 测试记录（evidenced_by）。"],
  ["测试用例编号说明", "本工作簿“用例序号”为工作簿内序号，不替代追踪库由工具分配的正式 TC 编号。"],
  ["执行状态", "所有用例均为待执行；实际结果、问题和结论应记录在测试记录/测试报告中。"],
];
info.getRange("A3:A9").format = { fill: blue, font: { bold: true }, verticalAlignment: "top", wrapText: true, borders: border };
info.getRange("B3:B9").format = bodyFormat;
info.getRange("A11:B15").values = [
  ["覆盖汇总", "数值"],
  ["活动需求总数", requirements.length],
  ["测试用例总数", null],
  ["已覆盖需求数", null],
  ["未覆盖需求数", null],
];
info.getRange("A11:B11").format = headerFormat;
info.getRange("A12:B15").format = bodyFormat;
info.getRange("B13").formulas = [["=COUNTA('测试用例'!$A$5:$A$" + (requirements.length + 4) + ")"]];
info.getRange("B14").formulas = [["=COUNTIF('需求覆盖'!$H$5:$H$" + (requirements.length + 4) + ",\"已覆盖\")"]];
info.getRange("B15").formulas = [["=COUNTIF('需求覆盖'!$H$5:$H$" + (requirements.length + 4) + ",\"未覆盖\")"]];
info.getRange("A17:H17").merge();
info.getRange("A17").values = [["范围说明"]];
info.getRange("A17:H17").format = { fill: navy, font: { bold: true, color: "#FFFFFF" }, horizontalAlignment: "left" };
info.getRange("A18:H20").merge();
info.getRange("A18").values = [["本用例集仅覆盖 SRS 和 IRS 需求。系统、交付、环境、合同等非 SRS/IRS 需求不在本软件测试用例表范围内，应由相应的系统验证、验收或其他测试文件覆盖。"]];
info.getRange("A18:H20").format = { fill: paleBlue, verticalAlignment: "top", wrapText: true, borders: border };
info.getRange("A3").format.columnWidth = 20;
info.getRange("B3").format.columnWidth = 110;
info.getRange("A18").format.rowHeight = 55;

// 测试用例页
cases.mergeCells("A1:M1");
cases.getRange("A1").values = [["测试用例（按活动需求逐条覆盖）"]];
cases.getRange("A1:M1").format = titleFormat;
cases.getRange("A1:M1").format.rowHeight = 30;
cases.mergeCells("A2:M2");
cases.getRange("A2").values = [["说明：验证输入、环境、数值、单位、接口方向和详细通过判据以“需求原文”及双方确认的软件接口协议/批准测试安排为准；资料未给出的部分标为待确认。"]];
cases.getRange("A2:M2").format = { fill: paleBlue, wrapText: true, verticalAlignment: "center", borders: border };
cases.getRange("A2:M2").format.rowHeight = 34;
cases.getRange("A4:M4").values = [[
  "用例序号", "测试用例名称", "来源需求标识符", "来源规格说明", "来源文档", "来源需求类别", "验证层级", "验证方法", "前置条件及测试数据", "测试步骤", "预期结果/通过判据", "证据要求", "执行状态",
]];
cases.getRange("A4:M4").format = headerFormat;
const caseRows = requirements.map((req, index) => {
  const route = routeRequirement(req);
  return [
    `CASE-${String(index + 1).padStart(3, "0")}`,
    `验证：${req.name}`,
    req.name,
    req.source?.document_code === "RSC2.AIS.SRS" ? "SRS" : "IRS",
    sourceDocumentName(req),
    sourceRequirementCategory(req),
    route.level,
    route.method,
    "按需求原文、已确认接口协议和批准测试安排准备；未明确的环境、数据、版本或设备状态待确认。",
    "1. 按来源定位确认验证对象、条件和判据。\n2. 在批准环境中施加或检查需求规定的对象。\n3. 记录结果并逐项与需求原文比对。",
    `符合需求原文：${req.description || req.source?.text || ""}`,
    "保留适用的测试记录、版本/配置记录、接口报文或日志、截图、实物或文件审查记录。",
    "待执行",
  ];
});
cases.getRange(`A5:M${requirements.length + 4}`).values = caseRows;
cases.getRange(`A5:M${requirements.length + 4}`).format = bodyFormat;
cases.getRange(`A5:A${requirements.length + 4}`).format.horizontalAlignment = "center";
cases.getRange(`C5:D${requirements.length + 4}`).format.horizontalAlignment = "center";
cases.getRange(`M5:M${requirements.length + 4}`).format.horizontalAlignment = "center";
cases.getRange(`A5:M${requirements.length + 4}`).format.rowHeight = 108;
const widths = [14, 32, 30, 15, 23, 46, 18, 25, 36, 46, 54, 36, 14];
for (let col = 0; col < widths.length; col++) cases.getCell(3, col).format.columnWidth = widths[col];
cases.freezePanes.freezeRows(4);
cases.freezePanes.freezeColumns(3);
cases.getRange(`M5:M${requirements.length + 4}`).dataValidation = { rule: { type: "list", values: ["待执行", "执行中", "通过", "不通过", "阻塞"] } };
cases.getRange(`M5:M${requirements.length + 4}`).conditionalFormats.add("containsText", { text: "通过", format: { fill: green, font: { color: "#006100" } } });
cases.getRange(`M5:M${requirements.length + 4}`).conditionalFormats.add("containsText", { text: "不通过", format: { fill: red, font: { color: "#9C0006" } } });
cases.getRange(`M5:M${requirements.length + 4}`).conditionalFormats.add("containsText", { text: "阻塞", format: { fill: amber, font: { color: "#9C6500" } } });
cases.tables.add(`A4:M${requirements.length + 4}`, true, "TestCases");

// 需求覆盖页
coverage.mergeCells("A1:I1");
coverage.getRange("A1").values = [["SRS/IRS 需求覆盖检查"]];
coverage.getRange("A1:I1").format = titleFormat;
coverage.getRange("A1:I1").format.rowHeight = 30;
coverage.mergeCells("A2:I2");
coverage.getRange("A2").values = [["本页仅从 SRS 和 IRS 需求标识符反查测试用例；“未覆盖”即为需补充用例的需求。本版本应显示 0 条未覆盖需求。"]];
coverage.getRange("A2:I2").format = { fill: paleBlue, wrapText: true, borders: border };
coverage.getRange("A4:I4").values = [["来源需求标识符", "来源需求类别", "需求原文", "来源文档", "来源定位", "建议验证层级", "对应工作簿用例", "覆盖状态", "说明"]];
coverage.getRange("A4:I4").format = headerFormat;
const coverageRows = requirements.map((req, index) => {
  const route = routeRequirement(req);
  const excelRow = index + 5;
  return [
    req.name,
    req.source?.document_code === "RSC2.AIS.SRS" ? "SRS" : "IRS",
    req.description || req.source?.text || "",
    sourceDocumentName(req),
    `${sourceFile(req)} / ${req.source?.locator ?? ""}`,
    route.level,
    `=IFERROR(INDEX('测试用例'!$A$5:$A$${requirements.length + 4},MATCH(A${excelRow},'测试用例'!$C$5:$C$${requirements.length + 4},0)),\"\")`,
    `=IF(COUNTIF('测试用例'!$C$5:$C$${requirements.length + 4},A${excelRow})>0,\"已覆盖\",\"未覆盖\")`,
    "",
  ];
});
coverage.getRange(`A5:I${requirements.length + 4}`).values = coverageRows.map((r) => r.map((v, i) => (i === 6 || i === 7 ? null : v)));
coverage.getRange(`G5:G${requirements.length + 4}`).formulas = coverageRows.map((r) => [r[6]]);
coverage.getRange(`H5:H${requirements.length + 4}`).formulas = coverageRows.map((r) => [r[7]]);
coverage.getRange(`A5:I${requirements.length + 4}`).format = bodyFormat;
coverage.getRange(`A5:A${requirements.length + 4}`).format.horizontalAlignment = "center";
coverage.getRange(`B5:H${requirements.length + 4}`).format.horizontalAlignment = "center";
coverage.getRange(`A5:I${requirements.length + 4}`).format.rowHeight = 90;
const coverageWidths = [32, 15, 60, 23, 50, 20, 18, 14, 34];
for (let col = 0; col < coverageWidths.length; col++) coverage.getCell(3, col).format.columnWidth = coverageWidths[col];
coverage.freezePanes.freezeRows(4);
coverage.freezePanes.freezeColumns(2);
coverage.getRange(`H5:H${requirements.length + 4}`).conditionalFormats.add("containsText", { text: "已覆盖", format: { fill: green, font: { color: "#006100" } } });
coverage.getRange(`H5:H${requirements.length + 4}`).conditionalFormats.add("containsText", { text: "未覆盖", format: { fill: red, font: { color: "#9C0006" } } });
coverage.tables.add(`A4:I${requirements.length + 4}`, true, "RequirementCoverage");

// 来源统计页
sources.mergeCells("A1:D1");
sources.getRange("A1").values = [["需求来源与可用性统计"]];
sources.getRange("A1:D1").format = titleFormat;
sources.getRange("A1:D1").format.rowHeight = 30;
sources.getRange("A3:D3").values = [["来源路径", "活动需求数", "当前文件状态", "处理说明"]];
sources.getRange("A3:D3").format = headerFormat;
sources.getRange(`A4:D${sourceRows.length + 3}`).values = sourceRows.map(([sourcePath, count, state]) => [
  sourcePath,
  count,
  state,
  state === "存在" ? "以受控原文及注册表来源定位生成。" : "文件缺失：当前用例使用注册表保存的原文；正式追踪提交前必须恢复来源并重新校验。",
]);
sources.getRange(`A4:D${sourceRows.length + 3}`).format = bodyFormat;
sources.getRange(`A4:D${sourceRows.length + 3}`).format.rowHeight = 34;
sources.getRange(`B4:B${sourceRows.length + 3}`).format.horizontalAlignment = "center";
sources.getRange(`C4:C${sourceRows.length + 3}`).format.horizontalAlignment = "center";
sources.getRange("A3").format.columnWidth = 75;
sources.getRange("B3").format.columnWidth = 16;
sources.getRange("C3").format.columnWidth = 18;
sources.getRange("D3").format.columnWidth = 70;
sources.freezePanes.freezeRows(3);
sources.getRange(`C4:C${sourceRows.length + 3}`).conditionalFormats.add("containsText", { text: "存在", format: { fill: green, font: { color: "#006100" } } });
sources.getRange(`C4:C${sourceRows.length + 3}`).conditionalFormats.add("containsText", { text: "缺失", format: { fill: red, font: { color: "#9C0006" } } });
sources.tables.add(`A3:D${sourceRows.length + 3}`, true, "SourceAvailability");

// 轻量结构和公式校验后导出
const check = await wb.inspect({ kind: "table", range: "需求覆盖!A1:I12", include: "values,formulas", tableMaxRows: 12, tableMaxCols: 9 });
console.log(check.ndjson);
const errors = await wb.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "formula error scan" });
console.log(errors.ndjson);
await fs.mkdir(path.dirname(outputPath), { recursive: true });
const xlsx = await SpreadsheetFile.exportXlsx(wb);
await xlsx.save(outputPath);
console.log(JSON.stringify({ outputPath, requirements: requirements.length, cases: caseRows.length, missingSourceCount, checksum: crypto.createHash("sha256").update(await fs.readFile(outputPath)).digest("hex") }));
