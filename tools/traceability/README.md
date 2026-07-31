# AIS 全周期追踪库工具

本工具以 `config/traceability/registry.jsonl` 作为唯一可信来源，管理需求、设计、
研制、调试和测试对象及其关系。`config/traceability/AIS全周期追踪矩阵.xlsx`
仅为自动生成的人工评审视图，不允许从 XLSX 反向修改 JSONL；两者由同一追踪流程同步更新。

旧《文档依赖关系.xlsx》属于人工维护资料，与本工具无关。本工具不读取、不迁移、
不校验、不更新该文件。

## 数据模型

`registry.jsonl` 每行是一条完整 JSON 记录：

- `record_type=object`：需求、功能、性能、接口、软件部件、配置项、调试项目、
  测试用例、测试记录或缺陷。
- `record_type=relation`：对象间的有向追踪关系。

对象编号由工具集中分配：

- 需求：`REQ-FUN-001`、`REQ-PER-001`、`REQ-IF-001` 等。
- 设计：`FUN-001`、`PER-001`、`IF-001`、`SW-CMP-001`、`SW-UNIT-001`。
- 研制与验证：`CI-001`、`DBG-001`、`TC-001`、`TR-001`、`DEF-001`。

编号一经写入不得修改或复用。对象停止使用时，将 `status` 改为 `inactive`；
不得删除记录后将编号分配给其他对象。

关系类型固定为：

- `derived_from`
- `realized_by`
- `allocated_to`
- `implemented_by`
- `verified_by`
- `evidenced_by`
- `affected_by`

关系端点方向约定：`from_id` 和 `to_id` 是记录端点，不应直接统一解释为“上游编号”和“下游编号”。
当前关系中，`realized_by`、`allocated_to`、`implemented_by`、`verified_by`、`evidenced_by`、
`affected_by` 按上游对象到下游对象记录；`derived_from` 按“派生对象 → 来源对象”记录。
因此，派生对象的语义下游追踪需要反向读取该关系，评审工作簿的“关系”页使用“起点编号/终点编号”，
并附带方向语义说明。

## 首次建立

下列命令确定性解析受控技术要求，按原有条款、列表项、表格行和完整段落保存
原文，同时回填现有 8 个功能及其上游关系：

```powershell
python -m tools.traceability bootstrap `
  --node "<workspace dependencies 返回的 Node.js 路径>" `
  --node-modules "<workspace dependencies 返回的 Node.js packages 路径>"
```

默认拒绝覆盖已经存在的 `registry.jsonl`。只有确认要从受控来源重新建立时，
才可显式使用 `--overwrite`。

## 生成前读取上下文

任何后续 AI 设计或验证任务开始前，必须先调用 `context`。例如：

```powershell
python -m tools.traceability context `
  --stage software-design `
  --query "AIS 信息接收" `
  --depth 2 `
  --output "process/<任务>/intermediate/trace_context.json"
```

可用阶段：

- `requirements`
- `function-design`
- `performance-design`
- `interface-design`
- `software-design`
- `development`
- `debugging`
- `testing`

也可以通过 `--id`、`--object-type`、`--document-code` 或 `--source-path`
进一步缩小范围。没有筛选条件时输出所有活动记录。

## 生成后提交增量

AI 不能直接改写 `registry.jsonl`，也不能自行指定正式编号。AI 应输出一个临时
增量 JSON，由 `apply-delta` 校验、分配编号、导出 XLSX 后原子提交。

最小增量示例：

```json
{
  "target_kind": "non_word",
  "validation": {
    "content_validated": true
  },
  "objects": [
    {
      "temp_id": "@performance",
      "object_type": "PER",
      "name": "性能设计对象名称",
      "source": {
        "document_code": "RSC1.AIS.SJ",
        "path": "process/<任务>/markdown/performance_design.md",
        "locator": "性能设计/对象名称",
        "text": "来源文件中可原样定位的文本",
        "sha256": "上述 text 的 UTF-8 SHA-256"
      }
    }
  ],
  "relations": [
    {
      "relation_type": "realized_by",
      "from_id": "REQ-PER-001",
      "to_id": "@performance",
      "source": {
        "document_code": "RSC1.AIS.JY",
        "path": "config/AIS船舶自动识别系统技术要求.md",
        "locator": "3.3/table-001/row-001",
        "text": "受控原文",
        "sha256": "受控原文的 UTF-8 SHA-256"
      }
    }
  ]
}
```

Word 类任务必须在增量中同时声明：

```json
{
  "target_kind": "word",
  "validation": {
    "content_validated": true,
    "word_structure_audit": true,
    "incremental_render_check": true
  }
}
```

提交命令：

```powershell
python -m tools.traceability apply-delta `
  "process/<任务>/intermediate/trace_delta.json" `
  --node "<workspace dependencies 返回的 Node.js 路径>" `
  --node-modules "<workspace dependencies 返回的 Node.js packages 路径>"
```

如果增量校验或 XLSX 导出失败，正式 JSONL 保持不变。

## 校验、审计与导出

```powershell
python -m tools.traceability validate
python -m tools.traceability audit
python -m tools.traceability export-xlsx `
  --node "<workspace dependencies 返回的 Node.js 路径>" `
  --node-modules "<workspace dependencies 返回的 Node.js packages 路径>"
```

`validate` 拒绝重复编号、错误前缀、未知对象类型、无效关系端点、循环关系、
没有上游需求的设计对象以及没有验证对象的测试用例。

`audit` 允许项目处于尚未完成的阶段，但会列出需求无下游、需求未验证、
设计无上游需求及测试用例无验证对象等覆盖问题。

派生 XLSX 固定包含：

- 对象
- 关系
- 正向追踪
- 反向追踪
- 关系方向
- 文档关系（由 `config/traceability/需求追踪关系.md` 确定性读取）
- 覆盖检查

“文档关系”页只复制权威 Markdown 中的文档/对象、向上追踪和向下追踪关系，
不将尚未建立的 SRS、SSDD、IDD、DBDD、STP、STD、STR 或测试对象补写进 `registry.jsonl`。
后续新增对象时，应同时保留其来源文档路径，并按该页的文档链建立可由原文支持的关系。
