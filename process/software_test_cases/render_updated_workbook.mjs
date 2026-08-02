import fs from "node:fs/promises";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const inputPath = "process/software_test_cases/intermediate/50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx";
const qaDir = "process/software_test_cases/qa";
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(inputPath));
await fs.mkdir(qaDir, { recursive: true });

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
  await fs.writeFile(`${qaDir}/recalculated-${safeName}.png`, new Uint8Array(await preview.arrayBuffer()));
}
console.log("rendered=8");
