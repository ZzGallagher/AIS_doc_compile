import fs from "node:fs/promises";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const sourcePath = "output/50.RSC1.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx";
const intermediatePath = "process/test_traceability/intermediate/test_traceability.md";
const groupHeaders = [
  "软件需求规格说明 SRS",
  "",
  "软件测试计划",
  "",
];
const fieldHeaders = [
  "需求规格名称/标识",
  "上一级需求章节号",
  "测试名称/标识",
  "本文档章节号",
];

function escapeMarkdownCell(value) {
  return String(value ?? "")
    .replaceAll("\\", "\\\\")
    .replaceAll("|", "\\|")
    .replaceAll("\r\n", "<br>")
    .replaceAll("\n", "<br>");
}

async function readRequirementNames(sourceFiles) {
  const result = new Map();
  for (const sourceFile of sourceFiles) {
    const content = await fs.readFile(sourceFile, "utf8");
    let currentHeading = null;
    for (const line of content.split(/\r?\n/)) {
      const heading = line.match(/^#{1,6}\s+(.+?)\s*$/);
      if (heading) {
        currentHeading = heading[1];
        continue;
      }
      const identifier = line.match(/^需求标识符：\s*(AIS_(?:SRS|IRS)_[A-Z0-9_]+)\s*$/);
      if (identifier) {
        if (!currentHeading) {
          throw new Error(`Requirement identifier without a preceding heading: ${identifier[1]}`);
        }
        if (result.has(identifier[1])) {
          throw new Error(`Duplicate requirement identifier in controlled specifications: ${identifier[1]}`);
        }
        result.set(identifier[1], currentHeading);
      }
    }
  }
  return result;
}

const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(sourcePath));
const coverageSheet = workbook.worksheets.getItem("需求覆盖");
const caseSheet = workbook.worksheets.getItem("测试用例");
const coverageRows = coverageSheet.getRange("A5:I102").values;
const caseRows = caseSheet.getRange("A5:C102").values;
const requirementNameByIdentifier = await readRequirementNames([
  "config/SRS_requirements.md",
  "config/IRS_requirements.md",
]);

const caseNameByRequirement = new Map();
for (const [, testName, requirementId] of caseRows) {
  if (typeof requirementId !== "string" || typeof testName !== "string") {
    throw new Error("Test-case row is missing a requirement identifier or test name.");
  }
  if (caseNameByRequirement.has(requirementId)) {
    throw new Error(`Duplicate test-case mapping for ${requirementId}`);
  }
  caseNameByRequirement.set(requirementId, testName);
}

const traceabilityRows = coverageRows
  .filter(([requirementId]) => typeof requirementId === "string")
  .map(([requirementId]) => {
    const testName = caseNameByRequirement.get(requirementId);
    const requirementName = requirementNameByIdentifier.get(requirementId);
    if (!testName) {
      throw new Error(`Requirement without a test case: ${requirementId}`);
    }
    if (!requirementName) {
      throw new Error(`Requirement name not found in controlled specifications: ${requirementId}`);
    }
    if (testName !== `TEST_${requirementId}`) {
      throw new Error(`Unexpected test-case name for ${requirementId}: ${testName}`);
    }
    return [
      `${escapeMarkdownCell(requirementName)}/${escapeMarkdownCell(requirementId)}`,
      "",
      escapeMarkdownCell(testName),
      "",
    ];
  });

if (traceabilityRows.length !== 98) {
  throw new Error(`Expected 98 requirements, got ${traceabilityRows.length}`);
}

const lines = [
  `| ${groupHeaders.map((header) => header ? `**${header}**` : "").join(" | ")} |`,
  "| --- | --- | --- | --- |",
  `| ${fieldHeaders.map((header) => `**${header}**`).join(" | ")} |`,
  ...traceabilityRows.map((row) => `| ${row.join(" | ")} |`),
];
await fs.writeFile(intermediatePath, `${lines.join("\n")}\n`, "utf8");
console.log(JSON.stringify({ rows: traceabilityRows.length, first: traceabilityRows[0], last: traceabilityRows.at(-1) }));
