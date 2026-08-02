import fs from "node:fs/promises";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const sourceXlsx = "output/50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx";
const intermediateDir = "process/software_test_cases/intermediate";
const qaDir = "process/software_test_cases/qa";
const intermediateXlsx = `${intermediateDir}/50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx`;
const intermediateMd = `${intermediateDir}/planned_test.md`;
const headers = ["用例序号", "测试用例名称", "来源需求类别", "验证层级", "验证方法"];

function escapeMarkdownCell(value) {
  return String(value ?? "")
    .replaceAll("\\", "\\\\")
    .replaceAll("|", "\\|")
    .replaceAll("\r\n", "<br>")
    .replaceAll("\n", "<br>");
}

await fs.mkdir(intermediateDir, { recursive: true });
await fs.mkdir(qaDir, { recursive: true });

const source = await FileBlob.load(sourceXlsx);
const workbook = await SpreadsheetFile.importXlsx(source);
const testSheet = workbook.worksheets.getItem("测试用例");
const sourceNames = testSheet.getRange("B5:B102").values;
const requirementIds = testSheet.getRange("C5:C102").values;

if (requirementIds.length !== 98 || sourceNames.length !== 98) {
  throw new Error(`Expected 98 test cases, got names=${sourceNames.length}, ids=${requirementIds.length}`);
}
if (!sourceNames.every(([name]) => typeof name === "string" && name.startsWith("验证："))) {
  throw new Error("Unexpected test-case name format; no update was exported.");
}
if (!requirementIds.every(([id]) => typeof id === "string" && id.startsWith("AIS_"))) {
  throw new Error("Unexpected source requirement identifier; no update was exported.");
}

const updatedNames = requirementIds.map(([id]) => [`TEST_${id}`]);
testSheet.getRange("B5:B102").values = updatedNames;

const testRows = testSheet.getRange("A5:H102").values;
const markdownLines = [
  `| ${headers.map((header) => `**${header}**`).join(" | ")} |`,
  "| --- | --- | --- | --- | --- |",
  ...testRows.map((row) => {
    const values = [row[0], row[1], row[5], row[6], row[7]].map(escapeMarkdownCell);
    return `| ${values.join(" | ")} |`;
  }),
];
await fs.writeFile(intermediateMd, `${markdownLines.join("\n")}\n`, "utf8");

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(intermediateXlsx);

const exportedWorkbook = await SpreadsheetFile.importXlsx(await FileBlob.load(intermediateXlsx));
const exportedTestSheet = exportedWorkbook.worksheets.getItem("测试用例");
const exportedNames = exportedTestSheet.getRange("B5:B102").values;
const exportedIds = exportedTestSheet.getRange("C5:C102").values;
if (exportedNames.length !== 98 || !exportedNames.every(([name], index) => name === `TEST_${exportedIds[index][0]}`)) {
  throw new Error("Exported workbook did not retain the required TEST_ naming convention.");
}
if (exportedNames.some(([name]) => name.includes("验证："))) {
  throw new Error("Exported workbook still contains the deprecated test-case name prefix.");
}
const exportedMarkdown = await fs.readFile(intermediateMd, "utf8");
if (exportedMarkdown !== `${markdownLines.join("\n")}\n`) {
  throw new Error("Markdown output does not match the updated test-case names.");
}
const formulaErrors = await exportedWorkbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "post-export formula error scan",
});
console.log(`formula_scan=${formulaErrors.ndjson}`);

for (const [sheetName, range] of [
  ["说明", "A1:B18"],
  ["测试用例", "A1:M24"],
  ["测试用例", "A25:M48"],
  ["测试用例", "A49:M72"],
  ["测试用例", "A73:M96"],
  ["测试用例", "A97:M102"],
  ["需求覆盖", "A1:I102"],
  ["来源统计", "A1:D5"],
]) {
  const safeName = sheetName === "测试用例" ? range.replaceAll(":", "-") : sheetName;
  const preview = await workbook.render({ sheetName, range, scale: 1, format: "png" });
  await fs.writeFile(`${qaDir}/updated-${safeName}.png`, new Uint8Array(await preview.arrayBuffer()));
}

console.log(JSON.stringify({
  updatedCases: updatedNames.length,
  first: updatedNames[0][0],
  last: updatedNames.at(-1)[0],
  intermediateXlsx,
  intermediateMd,
}));
