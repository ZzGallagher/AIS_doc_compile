import fs from "node:fs/promises";
import { SpreadsheetFile } from "@oai/artifact-tool";

const workbookPath = "G:/Project/AIS国标审核文件/config/traceability/AIS全周期追踪矩阵.xlsx";
const outputDir = "G:/Project/AIS国标审核文件/process/traceability_review/qa";
await fs.mkdir(outputDir, { recursive: true });
const workbook = await SpreadsheetFile.importXlsx(await fs.readFile(workbookPath));
const sheets = workbook.worksheets.items;
const summary = [];
for (const sheet of sheets) {
  const used = sheet.getUsedRange();
  const name = sheet.name;
  const inspect = await workbook.inspect({
    kind: "table",
    range: `${name}!A1:Z40`,
    include: "values,formulas",
    tableMaxRows: 40,
    tableMaxCols: 26,
  });
  await fs.writeFile(`${outputDir}/sheet_${sheets.indexOf(sheet) + 1}_inspect.ndjson`, inspect.ndjson ?? "", "utf8");
  const preview = await workbook.render({ sheetName: name, autoCrop: "all", scale: 1, format: "png" });
  await fs.writeFile(`${outputDir}/sheet_${sheets.indexOf(sheet) + 1}_preview.png`, new Uint8Array(await preview.arrayBuffer()));
  summary.push({ name, usedAddress: used?.address ?? null, inspectFile: `sheet_${sheets.indexOf(sheet) + 1}_inspect.ndjson`, previewFile: `sheet_${sheets.indexOf(sheet) + 1}_preview.png` });
}
for (const [name, range] of [["对象", "A1:N40"], ["关系", "A1:K40"]]) {
  const preview = await workbook.render({ sheetName: name, range, scale: 1, format: "png" });
  await fs.writeFile(`${outputDir}/${name}_top40.png`, new Uint8Array(await preview.arrayBuffer()));
}
for (const [term, name] of [["derived_from", "derived_from_matches"], ["REQ-GEN-001", "req_gen_001_matches"]]) {
  const match = await workbook.inspect({ kind: "match", searchTerm: term, options: { maxResults: 10 } });
  await fs.writeFile(`${outputDir}/${name}.ndjson`, match.ndjson ?? "", "utf8");
}
console.log(JSON.stringify(summary, null, 2));
