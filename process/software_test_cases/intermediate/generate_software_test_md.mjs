import fs from "node:fs/promises";
import { SpreadsheetFile } from "@oai/artifact-tool";

const root = "G:/Project/AIS国标审核文件";
const inputPath = `${root}/output/49.RSC2.AIS.CSY_AIS船舶自动识别系统软件测试用例.xlsx`;
const outputPath = `${root}/process/software_test_cases/intermediate/software_test.md`;

const workbook = await SpreadsheetFile.importXlsx(await fs.readFile(inputPath));
const sheet = workbook.worksheets.getItem("测试用例");
const values = sheet.getUsedRange().values;
const expectedHeaders = [
  "用例序号",
  "测试用例名称",
  "来源需求标识符",
  "来源规格说明",
  "来源文档",
  "来源需求类别",
  "验证层级",
  "验证方法",
  "前置条件及测试数据",
  "测试步骤",
  "预期结果/通过判据",
  "证据要求",
  "执行状态",
];

if (JSON.stringify(values[3].slice(0, expectedHeaders.length)) !== JSON.stringify(expectedHeaders)) {
  throw new Error("测试用例工作表表头与预期不一致。");
}

const rows = values.slice(4).filter((row) => row.some((cell) => cell !== null && cell !== undefined && cell !== ""));
const seenCaseNumbers = new Set();
const seenRequirementIds = new Set();

function cell(row, index, label) {
  const value = row[index];
  if (typeof value !== "string" || value.trim() === "") throw new Error(`${label}为空或不是文字。`);
  return value.trim();
}

function markdownCell(value) {
  return value.replace(/\r?\n/g, "；").replace(/\|/g, "\\|");
}

const sections = rows.map((row, index) => {
  const caseNumber = cell(row, 0, `第 ${index + 1} 条用例序号`);
  const name = cell(row, 1, `第 ${index + 1} 条测试用例名称`);
  const requirementId = cell(row, 2, `第 ${index + 1} 条来源需求标识符`);
  const precondition = cell(row, 8, `第 ${index + 1} 条前置条件及测试数据`);
  const steps = cell(row, 9, `第 ${index + 1} 条测试步骤`);
  const expected = cell(row, 10, `第 ${index + 1} 条预期结果/通过判据`);
  if (seenCaseNumbers.has(caseNumber)) throw new Error(`重复用例序号：${caseNumber}`);
  if (seenRequirementIds.has(requirementId)) throw new Error(`重复来源需求标识符：${requirementId}`);
  seenCaseNumbers.add(caseNumber);
  seenRequirementIds.add(requirementId);
  return [
    `## ${markdownCell(caseNumber)}｜${markdownCell(name)}`,
    "",
    "| 字段 | 内容 |",
    "| --- | --- |",
    `| 用例序号 | ${markdownCell(caseNumber)} |`,
    `| 测试用例名称 | ${markdownCell(name)} |`,
    `| 来源需求标识符 | ${markdownCell(requirementId)} |`,
    `| 前置条件及测试数据 | ${markdownCell(precondition)} |`,
    `| 测试步骤 | ${markdownCell(steps)} |`,
    `| 预期结果/通过判据 | ${markdownCell(expected)} |`,
  ].join("\n");
});

if (rows.length === 0) throw new Error("测试用例工作表没有数据行。");
const markdown = `${sections.join("\n\n")}\n`;
await fs.writeFile(outputPath, markdown, "utf8");
console.log(JSON.stringify({ inputPath, outputPath, caseCount: rows.length, firstCase: rows[0][0], lastCase: rows.at(-1)[0] }));
