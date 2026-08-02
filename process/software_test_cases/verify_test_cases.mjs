import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const root = process.cwd();
const inputPath = path.join(root, "output", "50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx");
const qaDir = path.join(root, "process", "software_test_cases", "qa");
await fs.mkdir(qaDir, { recursive: true });
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(inputPath));

const checks = [
  ["说明", "A1:H20", "说明页.png"],
  ["测试用例", "A1:M12", "测试用例-首段.png"],
  ["测试用例", "A90:M102", "测试用例-末段.png"],
  ["需求覆盖", "A1:I12", "需求覆盖-首段.png"],
  ["需求覆盖", "A90:I102", "需求覆盖-末段.png"],
  ["来源统计", "A1:D13", "来源统计.png"],
];
for (const [sheetName, range, fileName] of checks) {
  const preview = await workbook.render({ sheetName, range, scale: 1, format: "png" });
  await fs.writeFile(path.join(qaDir, fileName), new Uint8Array(await preview.arrayBuffer()));
}
const endCoverage = await workbook.inspect({ kind: "table", range: "需求覆盖!A90:I102", include: "values,formulas", tableMaxRows: 13, tableMaxCols: 9 });
console.log(endCoverage.ndjson);
const formulaErrors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "post-export formula error scan" });
console.log(formulaErrors.ndjson);
