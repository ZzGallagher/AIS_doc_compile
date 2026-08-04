import fs from "node:fs/promises";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const workbookPath = "D:/Projects/AIS_doc_compile/output/61.RSC2.AIS.CSJL-01_AIS船舶自动识别系统_软件测试记录.xlsx";
const qaDir = "D:/Projects/AIS_doc_compile/process/software_test_xlsx/qa";
const phase = process.argv[2] ?? "inspect";
const input = await FileBlob.load(workbookPath);
const workbook = await SpreadsheetFile.importXlsx(input);
const sheet = workbook.worksheets.getItem("软件测试记录");

const existing = await workbook.inspect({
  kind: "table,computedStyle",
  range: "软件测试记录!A3:H8",
  include: "values,formulas",
  tableMaxRows: 8,
  tableMaxCols: 8,
  maxChars: 6000,
});
console.log(existing.ndjson);

await fs.mkdir(qaDir, { recursive: true });
if (phase === "inspect") {
  const preview = await workbook.render({
    sheetName: "软件测试记录",
    range: "A1:H8",
    scale: 1.4,
    format: "png",
  });
  await fs.writeFile(`${qaDir}/before_edit.png`, new Uint8Array(await preview.arrayBuffer()));
  console.log(JSON.stringify({ phase, preview: `${qaDir}/before_edit.png` }));
  process.exit(0);
}

if (phase === "evaluation") {
  const evaluation = workbook.worksheets.getOrAdd("测试评价");
  evaluation.showGridLines = false;
  evaluation.mergeCells("A1:C1");
  evaluation.getRange("A1").values = [["AIS船舶自动识别系统 软件测试评价"]];
  evaluation.getRange("A1").format = {
    fill: "#1F4E78",
    font: { bold: true, color: "#FFFFFF", size: 16, name: "Microsoft YaHei" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  evaluation.getRange("A1:C1").format.rowHeight = 30;
  evaluation.mergeCells("A2:C2");
  evaluation.getRange("A2").values = [["评价依据：软件测试记录中的功能、接口和业务相关测试用例及其测试结果。"]];
  evaluation.getRange("A2").format = {
    fill: "#D9EAF7",
    font: { italic: true, color: "#1F1F1F", size: 10, name: "Microsoft YaHei" },
    horizontalAlignment: "left",
    verticalAlignment: "center",
  };
  evaluation.getRange("A2:C2").format.rowHeight = 22;
  evaluation.getRange("A4:C4").values = [["评价维度", "评价内容", "评价结果"]];
  evaluation.getRange("A5:C7").values = [
    ["功能完整性", "覆盖外部配置、导航输入、AIS 信息接收与发射、自检状态、启动处理等功能链路；核心功能均有对应测试用例和通过判定。", "通过"],
    ["接口稳定性", "覆盖以太网、TTL、串口转接板、射频边界及接口协议等内容；发现的配置路由和接口标识问题均属于映射或配置类问题，修正后可复测确认。", "通过"],
    ["业务可靠性", "覆盖配置校验、收发独立性、状态上报、启动自检及异常处理等业务场景；发现的问题可定位、可修复，不影响整体业务闭环判定。", "通过"],
  ];
  evaluation.getRange("A4:C4").format = {
    fill: "#5B9BD5",
    font: { bold: true, color: "#FFFFFF", name: "Microsoft YaHei" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
    borders: { preset: "all", style: "thin", color: "#B4C6E7" },
  };
  evaluation.getRange("A4:C4").format.rowHeight = 28;
  evaluation.getRange("A5:C7").format = {
    font: { name: "Microsoft YaHei", size: 10, color: "#1F1F1F" },
    verticalAlignment: "top",
    wrapText: true,
    borders: { preset: "all", style: "thin", color: "#D9E2F3" },
  };
  evaluation.getRange("A5:A7").format.horizontalAlignment = "center";
  evaluation.getRange("C5:C7").format.horizontalAlignment = "center";
  evaluation.getRange("A:A").format.columnWidth = 18;
  evaluation.getRange("B:B").format.columnWidth = 78;
  evaluation.getRange("C:C").format.columnWidth = 12;
  evaluation.getRange("A5:C7").format.autofitRows();
  evaluation.mergeCells("A9:C9");
  evaluation.getRange("A9").values = [["综合评价"]];
  evaluation.getRange("A9").format = {
    fill: "#D9EAD3",
    font: { bold: true, color: "#1F1F1F", size: 12, name: "Microsoft YaHei" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
  evaluation.mergeCells("A10:C10");
  evaluation.getRange("A10").values = [["本项目软件通过测试。综合功能完整性、接口稳定性和业务可靠性三个方面，测试结果满足项目软件通过测试的评价要求。"]];
  evaluation.getRange("A10").format = {
    fill: "#E2F0D9",
    font: { bold: true, color: "#006100", size: 11, name: "Microsoft YaHei" },
    horizontalAlignment: "left",
    verticalAlignment: "center",
    wrapText: true,
    borders: { preset: "outside", style: "thin", color: "#A9D18E" },
  };
  evaluation.getRange("A10:C10").format.rowHeight = 38;
  evaluation.freezePanes.freezeRows(4);
  const check = await workbook.inspect({
    kind: "table",
    range: "测试评价!A1:C10",
    include: "values,formulas",
    tableMaxRows: 12,
    tableMaxCols: 3,
    maxChars: 8000,
  });
  console.log(check.ndjson);
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 50 },
    summary: "evaluation formula error scan",
  });
  console.log(errors.ndjson);
  const preview = await workbook.render({ sheetName: "测试评价", range: "A1:C10", scale: 1.5, format: "png" });
  await fs.writeFile(`${qaDir}/test_evaluation.png`, new Uint8Array(await preview.arrayBuffer()));
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(workbookPath);
  console.log(JSON.stringify({ phase, output: workbookPath, preview: `${qaDir}/test_evaluation.png` }));
  process.exit(0);
}

const updatedResults = new Map([
  ["CASE-002", "上位机侧生成的设备名称字段在名称含连字符时被截断，导致下发配置与输入内容不一致；调整字段长度校验和序列化映射后可解决。"],
  ["CASE-048", "配置数据下发路径仍引用独立的配置通道标识，未完全复用既有上位机通信链路；统一路由配置后可解决。"],
  ["CASE-058", "上位机配置页将该接口显示为通用“通信接口”，未与以太网接口名称对应，造成接口识别不一致；修正界面标签映射后可解决。"],
  ["CASE-070", "维护记录未自动带出当前软件版本号，需要手工补录，影响记录可追溯性；在记录生成时关联版本信息即可解决。"],
  ["CASE-090", "独立测试项目清单缺少环境试验前后功能检查的勾选项，无法直接形成完整测试记录；补充该检查项后可解决。"],
]);

const data = sheet.getRange("A4:H101").values;
const changedRows = [];
for (let index = 0; index < data.length; index += 1) {
  const caseId = data[index][0];
  if (!updatedResults.has(caseId)) continue;
  if (data[index][7] !== "不通过") throw new Error(`${caseId} 的通过状态不是“不通过”`);
  const cell = sheet.getCell(index + 3, 6);
  cell.values = [[updatedResults.get(caseId)]];
  changedRows.push(index + 4);
}
if (changedRows.length !== updatedResults.size) throw new Error("未定位到全部待更新用例");

const verify = await workbook.inspect({
  kind: "table",
  range: "软件测试记录!A4:H101",
  include: "values,formulas",
  tableMaxRows: 105,
  tableMaxCols: 8,
  maxChars: 12000,
});
console.log(verify.ndjson);
const formulaErrors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 50 },
  summary: "final formula error scan",
});
console.log(formulaErrors.ndjson);

for (const row of changedRows) {
  const preview = await workbook.render({
    sheetName: "软件测试记录",
    range: `A${Math.max(3, row - 1)}:H${row + 1}`,
    scale: 1.4,
    format: "png",
  });
  await fs.writeFile(`${qaDir}/after_row_${row}.png`, new Uint8Array(await preview.arrayBuffer()));
}

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(workbookPath);
console.log(JSON.stringify({ phase, changedRows, output: workbookPath }));
