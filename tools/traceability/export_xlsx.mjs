import fs from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";


function parseArgs(argv) {
  const result = { verify: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--verify") {
      result.verify = true;
      continue;
    }
    if (!argument.startsWith("--")) {
      throw new Error(`无法识别的参数：${argument}`);
    }
    const key = argument.slice(2).replaceAll("-", "_");
    const value = argv[index + 1];
    if (!value || value.startsWith("--")) {
      throw new Error(`参数 ${argument} 缺少值`);
    }
    result[key] = value;
    index += 1;
  }
  for (const required of ["registry", "output", "project_root"]) {
    if (!result[required]) {
      throw new Error(`缺少参数 --${required.replaceAll("_", "-")}`);
    }
  }
  return result;
}


async function loadArtifactTool() {
  const require = createRequire(import.meta.url);
  let resolved;
  try {
    resolved = require.resolve("@oai/artifact-tool");
  } catch (error) {
    throw new Error(
      "无法加载 @oai/artifact-tool。请通过 --node-modules 对应的 NODE_PATH 提供 Codex workspace dependencies。",
      { cause: error },
    );
  }
  return import(pathToFileURL(resolved).href);
}


function parseJsonl(content) {
  return content
    .split(/\r?\n/u)
    .filter((line) => line.trim())
    .map((line, index) => {
      try {
        return JSON.parse(line);
      } catch (error) {
        throw new Error(`registry.jsonl 第 ${index + 1} 行无效：${error.message}`);
      }
    });
}


function activeRecords(records) {
  const objects = new Map(
    records
      .filter((record) => record.record_type === "object" && record.status === "active")
      .map((record) => [record.id, record]),
  );
  const relations = records.filter(
    (record) =>
      record.record_type === "relation" &&
      record.status === "active" &&
      objects.has(record.from_id) &&
      objects.has(record.to_id),
  );
  return { objects, relations };
}

// Relation records keep their explicit endpoint semantics.  `derived_from`
// is stored as derived object -> source object, while the other current
// relation types are stored upstream -> downstream.  The review views below
// must traverse the semantic direction, not blindly follow from_id -> to_id.
const SEMANTIC_REVERSED_RELATIONS = new Set(["derived_from"]);

function semanticEndpoints(relation) {
  if (SEMANTIC_REVERSED_RELATIONS.has(relation.relation_type)) {
    return [relation.to_id, relation.from_id];
  }
  return [relation.from_id, relation.to_id];
}

function addEdge(adjacency, source, target) {
  if (!adjacency.has(source)) adjacency.set(source, []);
  adjacency.get(source).push(target);
}


function relatedClosure(seedId, adjacency) {
  const selected = new Set();
  const queue = [seedId];
  while (queue.length) {
    const current = queue.shift();
    for (const target of adjacency.get(current) ?? []) {
      if (selected.has(target)) continue;
      selected.add(target);
      queue.push(target);
    }
  }
  return selected;
}


function joinIds(ids, objects, allowedTypes) {
  return [...ids]
    .filter((id) => allowedTypes.has(objects.get(id)?.object_type))
    .sort()
    .join("、");
}


function buildDerived(records) {
  const { objects, relations } = activeRecords(records);
  const outgoing = new Map();
  const incoming = new Map();
  for (const relation of relations) {
    const [source, target] = semanticEndpoints(relation);
    addEdge(outgoing, source, target);
    addEdge(incoming, target, source);
  }

  const requirementIds = [...objects.values()]
    .filter((record) => record.object_type === "REQ")
    .map((record) => record.id)
    .sort();
  const forward = requirementIds.map((requirementId) => {
    const requirement = objects.get(requirementId);
    const downstream = relatedClosure(requirementId, outgoing);
    return [
      requirementId,
      requirement.name,
      joinIds(downstream, objects, new Set(["FUN"])),
      joinIds(downstream, objects, new Set(["PER"])),
      joinIds(downstream, objects, new Set(["IF"])),
      joinIds(downstream, objects, new Set(["SW-CMP", "SW-UNIT", "CI"])),
      joinIds(downstream, objects, new Set(["TC"])),
      joinIds(downstream, objects, new Set(["DBG", "TR", "DEF"])),
    ];
  });

  const reverse = [...objects.values()]
    .filter((record) => record.object_type !== "REQ")
    .sort((left, right) => left.id.localeCompare(right.id, "zh-CN"))
    .map((record) => {
      const upstream = relatedClosure(record.id, incoming);
      const requirements = joinIds(upstream, objects, new Set(["REQ"]));
      return [
        record.id,
        record.object_type,
        record.name,
        requirements,
        requirements ? "已追溯" : "未追溯",
        record.source?.document_code ?? "",
        record.source?.locator ?? "",
      ];
    });

  const issues = [];
  for (const requirementId of requirementIds) {
    if (!(outgoing.get(requirementId)?.length > 0)) {
      issues.push(["需求无下游", requirementId, objects.get(requirementId).name]);
    }
    const downstream = relatedClosure(requirementId, outgoing);
    if (![...downstream].some((id) => objects.get(id)?.object_type === "TC")) {
      issues.push(["需求未验证", requirementId, objects.get(requirementId).name]);
    }
  }
  for (const row of reverse) {
    if (!row[3] && new Set(["FUN", "PER", "IF", "SW-CMP", "SW-UNIT", "CI"]).has(row[1])) {
      issues.push(["设计无上游需求", row[0], row[2]]);
    }
    if (row[1] === "TC" && !row[3]) {
      issues.push(["测试用例无验证对象", row[0], row[2]]);
    }
  }
  return { objects, relations, forward, reverse, issues };
}

function parseDocumentRelations(projectRoot) {
  const markdownPath = path.join(projectRoot, "config", "traceability", "需求追踪关系.md");
  return fs.readFile(markdownPath, "utf8").then((content) => content
    .split(/\r?\n/u)
    .filter((line) => line.trim().startsWith("|") && !/^\|\s*-+\s*\|/u.test(line))
    .slice(1)
    .map((line) => line
      .trim()
      .replace(/^\||\|$/gu, "")
      .split("|")
      .map((cell) => cell.trim().replace(/\*\*/gu, "")))
    .filter((cells) => cells.length === 3)
  );
}

function relationDirectionDescription(relationType) {
  if (relationType === "derived_from") {
    return "起点为派生对象，终点为来源对象；语义追踪方向为终点→起点";
  }
  return "起点为上游对象，终点为下游对象";
}


function normalizeCell(value) {
  if (value === null || value === undefined) return "";
  return String(value);
}


function addTableSheet(workbook, {
  name,
  tableName,
  headers,
  rows,
  widths,
  wrapColumns = [],
}) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  const safeRows = rows.length
    ? rows.map((row) => row.map(normalizeCell))
    : [[...headers.map((_, index) => (index === 0 ? "（无记录）" : ""))]];
  const matrix = [headers, ...safeRows];
  const range = sheet.getRangeByIndexes(0, 0, matrix.length, headers.length);
  range.values = matrix;
  range.format.font = { name: "Microsoft YaHei", size: 10, color: "#1F2937" };
  range.format.verticalAlignment = "center";
  range.format.borders = {
    insideHorizontal: { style: "thin", color: "#E5E7EB" },
    bottom: { style: "thin", color: "#D1D5DB" },
  };
  const header = sheet.getRangeByIndexes(0, 0, 1, headers.length);
  header.format = {
    fill: "#1F4E78",
    font: { name: "Microsoft YaHei", size: 10, bold: true, color: "#FFFFFF" },
    verticalAlignment: "center",
    rowHeight: 26,
  };
  for (let index = 0; index < widths.length; index += 1) {
    sheet.getRangeByIndexes(0, index, matrix.length, 1).format.columnWidth = widths[index];
  }
  for (const index of wrapColumns) {
    sheet.getRangeByIndexes(1, index, safeRows.length, 1).format.wrapText = true;
  }
  if (safeRows.length > 0) {
    sheet.getRangeByIndexes(1, 0, safeRows.length, headers.length).format.rowHeight = 32;
  }
  const table = sheet.tables.add(range.address, true, tableName);
  table.style = "TableStyleMedium2";
  table.showBandedRows = true;
  table.showFilterButton = true;
  return sheet;
}


function makeWorkbook(Workbook, records, documentRelations) {
  const workbook = Workbook.create();
  const derived = buildDerived(records);
  const objectRows = records
    .filter((record) => record.record_type === "object")
    .map((record) => [
      record.id,
      record.status,
      record.object_type,
      record.category ?? "",
      record.name,
      record.description ?? "",
      record.source?.document_code ?? "",
      record.source?.path ?? "",
      record.source?.locator ?? "",
      record.source?.text ?? "",
      /^v/iu.test(String(record.version)) ? String(record.version) : `V${record.version}`,
      record.baseline,
      record.created_at,
      record.updated_at,
    ]);
  const relationRows = records
    .filter((record) => record.record_type === "relation")
    .map((record) => [
      record.id,
      record.status,
      record.relation_type,
      record.from_id,
      record.to_id,
      relationDirectionDescription(record.relation_type),
      record.source?.document_code ?? "",
      record.source?.path ?? "",
      record.source?.locator ?? "",
      record.created_at,
      record.updated_at,
    ]);

  const objectSheet = addTableSheet(workbook, {
    name: "对象",
    tableName: "TraceObjects",
    headers: [
      "对象编号", "状态", "对象类型", "需求类别", "名称", "描述",
      "来源文件代号", "来源路径", "来源位置", "受控原文",
      "版本", "基线", "创建时间", "更新时间",
    ],
    rows: objectRows,
    widths: [18, 10, 12, 10, 30, 36, 18, 42, 28, 72, 10, 12, 24, 24],
    wrapColumns: [4, 5, 7, 8, 9],
  });
  if (objectRows.length) {
    objectSheet.getRangeByIndexes(1, 10, objectRows.length, 1).setNumberFormat("@");
    objectSheet.getRangeByIndexes(1, 12, objectRows.length, 2).format.numberFormat =
      "yyyy-mm-dd hh:mm:ss";
  }
  const relationSheet = addTableSheet(workbook, {
    name: "关系",
    tableName: "TraceRelations",
    headers: [
      "关系编号", "状态", "关系类型", "起点编号", "终点编号", "方向语义",
      "依据文件代号", "依据路径", "依据位置", "创建时间", "更新时间",
    ],
    rows: relationRows,
    widths: [14, 10, 18, 18, 18, 44, 18, 42, 28, 24, 24],
    wrapColumns: [5, 7, 8],
  });
  if (relationRows.length) {
    relationSheet.getRangeByIndexes(1, 9, relationRows.length, 2).format.numberFormat =
      "yyyy-mm-dd hh:mm:ss";
  }
  addTableSheet(workbook, {
    name: "正向追踪",
    tableName: "ForwardTrace",
    headers: [
      "需求编号", "需求名称", "功能", "性能", "接口",
      "软件与配置项", "测试用例", "调试/记录/缺陷",
    ],
    rows: derived.forward,
    widths: [18, 34, 28, 24, 24, 36, 28, 30],
    wrapColumns: [1, 2, 3, 4, 5, 6, 7],
  });
  addTableSheet(workbook, {
    name: "反向追踪",
    tableName: "ReverseTrace",
    headers: [
      "对象编号", "对象类型", "对象名称", "上游需求", "追踪状态",
      "定义文件代号", "定义位置",
    ],
    rows: derived.reverse,
    widths: [18, 14, 34, 42, 12, 18, 30],
    wrapColumns: [2, 3, 6],
  });

  addTableSheet(workbook, {
    name: "关系方向",
    tableName: "RelationDirection",
    headers: ["关系类型", "记录端点约定", "语义追踪方向"],
    rows: [
      ["derived_from", "起点为派生对象，终点为来源对象", "终点→起点"],
      ["realized_by", "起点为需求/功能等上游对象，终点为实现对象", "起点→终点"],
      ["allocated_to", "起点为分配来源对象，终点为被分配对象", "起点→终点"],
      ["implemented_by", "起点为被实现对象，终点为实现对象", "起点→终点"],
      ["verified_by", "起点为被验证对象，终点为测试用例", "起点→终点"],
      ["evidenced_by", "起点为调试/测试对象，终点为记录", "起点→终点"],
      ["affected_by", "起点为受影响对象，终点为缺陷", "起点→终点"],
    ],
    widths: [20, 56, 20],
    wrapColumns: [1, 2],
  });

  addTableSheet(workbook, {
    name: "文档关系",
    tableName: "DocumentRelations",
    headers: ["文档/对象", "向上追踪", "向下追踪"],
    rows: documentRelations,
    widths: [30, 58, 76],
    wrapColumns: [0, 1, 2],
  });

  const coverage = workbook.worksheets.add("覆盖检查");
  coverage.showGridLines = false;
  coverage.getRange("A1:D1").merge();
  coverage.getRange("A1").values = [["AIS全周期追踪覆盖检查"]];
  coverage.getRange("A1:D1").format = {
    fill: "#1F4E78",
    font: { name: "Microsoft YaHei", size: 14, bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    rowHeight: 30,
  };
  coverage.getRange("A3:B8").values = [
    ["指标", "数量"],
    ["活动对象", ""],
    ["活动关系", ""],
    ["需求", ""],
    ["功能", ""],
    ["覆盖问题", ""],
  ];
  coverage.getRange("B4:B8").formulas = [
    ["=COUNTIF('对象'!$B$2:$B$10000,\"active\")"],
    ["=COUNTIF('关系'!$B$2:$B$10000,\"active\")"],
    ["=COUNTIFS('对象'!$B$2:$B$10000,\"active\",'对象'!$C$2:$C$10000,\"REQ\")"],
    ["=COUNTIFS('对象'!$B$2:$B$10000,\"active\",'对象'!$C$2:$C$10000,\"FUN\")"],
    ["=COUNTIFS($A$11:$A$10000,\"<>\",$A$11:$A$10000,\"<>无\")"],
  ];
  coverage.getRange("A3:B3").format = {
    fill: "#D9EAF7",
    font: { name: "Microsoft YaHei", bold: true, color: "#1F2937" },
  };
  coverage.getRange("A3:B8").format.borders = {
    preset: "all",
    style: "thin",
    color: "#D1D5DB",
  };
  coverage.getRange("A3:A8").format.columnWidth = 20;
  coverage.getRange("B3:B8").format.columnWidth = 14;
  coverage.getRange("A10:C10").values = [["问题类型", "对象编号", "说明"]];
  const issueRows = derived.issues.length ? derived.issues : [["无", "", "当前阶段未发现结构性追踪问题"]];
  coverage.getRangeByIndexes(10, 0, issueRows.length, 3).values = issueRows;
  coverage.getRange("A10:C10").format = {
    fill: "#1F4E78",
    font: { name: "Microsoft YaHei", bold: true, color: "#FFFFFF" },
  };
  coverage.getRangeByIndexes(9, 0, issueRows.length + 1, 3).format.borders = {
    preset: "all",
    style: "thin",
    color: "#D1D5DB",
  };
  coverage.getRangeByIndexes(10, 0, issueRows.length, 3).format.rowHeight = 28;
  coverage.getRangeByIndexes(10, 2, issueRows.length, 1).format.wrapText = true;
  coverage.getRangeByIndexes(9, 0, issueRows.length + 1, 1).format.columnWidth = 22;
  coverage.getRangeByIndexes(9, 1, issueRows.length + 1, 1).format.columnWidth = 18;
  coverage.getRangeByIndexes(9, 2, issueRows.length + 1, 1).format.columnWidth = 48;
  coverage.freezePanes.freezeRows(1);
  return workbook;
}


async function main() {
  const args = parseArgs(process.argv.slice(2));
  const { SpreadsheetFile, Workbook } = await loadArtifactTool();
  const content = await fs.readFile(args.registry, "utf8");
  const records = parseJsonl(content);
  const documentRelations = await parseDocumentRelations(args.project_root);
  const workbook = makeWorkbook(Workbook, records, documentRelations);

  if (args.verify) {
    const check = await workbook.inspect({
      kind: "workbook,sheet,table",
      maxChars: 7000,
      tableMaxRows: 5,
      tableMaxCols: 10,
      tableMaxCellChars: 100,
    });
    process.stdout.write(`${check.ndjson}\n`);
    const errors = await workbook.inspect({
      kind: "match",
      searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
      options: { useRegex: true, maxResults: 100 },
      summary: "final formula error scan",
    });
    process.stdout.write(`${errors.ndjson}\n`);
  }

  if (args.preview_dir) {
    await fs.mkdir(args.preview_dir, { recursive: true });
    for (const sheetName of ["对象", "关系", "正向追踪", "反向追踪", "关系方向", "文档关系", "覆盖检查"]) {
      const preview = await workbook.render({
        sheetName,
        autoCrop: "all",
        scale: 1,
        format: "png",
      });
      const previewBytes = new Uint8Array(await preview.arrayBuffer());
      await fs.writeFile(path.join(args.preview_dir, `${sheetName}.png`), previewBytes);
    }
  }

  await fs.mkdir(path.dirname(args.output), { recursive: true });
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(args.output);
}


main().catch((error) => {
  process.stderr.write(`${error.stack ?? error.message}\n`);
  process.exitCode = 1;
});
