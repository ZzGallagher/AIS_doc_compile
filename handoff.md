# AIS 文档 Agent 系统设计交接说明

> 面向完全没有此前聊天上下文的新 Agent。
>
> 工作区：`D:\Projects\AIS_doc_compile`
>
> 交接日期：2026-08-09
>
> 当前状态：现有文档生产工具链基本闭环；新的 Agent 编排系统尚未开始实现，目前完成了目标、架构边界和实施顺序的讨论与对齐。

## 1. 接手后先读什么

开始任何实现或修改前，依次阅读：

1. 项目根目录 `AGENTS.md`；
2. 项目根目录 `README.md`；
3. `docs_spec/LLM多段正文Markdown生成全局约束.md`；
4. `tools/traceability/README.md`；
5. `tools/word_template_inserter/README.md`；
6. 与当前实现任务直接相关的 `docs_spec/*_prompt.md`。

不要把 `docs_spec/spec/KX_spec.md` 作为新 Agent 系统的架构依据。用户已明确说明，该文件是项目早期产物，本次方案不沿用其文档模型思路。

## 2. 现有项目已经完成的能力

项目现有文档生产链已经基本闭环：

```text
人工维护 config 组件
        +
LLM 按 docs_spec Prompt 生成受控 Markdown 组件
        +
word_template_inserter 将组件填入带 Tag 的 Word 模板
        ↓
结构审计、WPS 增量渲染检查
        ↓
正式 DOCX
```

用户已经完成：

- Word 模板的人工制作；
- 模板中所有所需内容控件 Tag 的添加；
- 绝大部分 `docs_spec` Prompt 的人工维护；
- 大量人工 `config` 组件的维护；
- `word_template_inserter` 的开发和验证；
- 全周期追踪库及相关工具的初步建设；
- WPS Writer 导出 PDF 和 Poppler 页面检查流程。

因此新系统不应重新设计模板、Tag、Markdown 协议或 Word Renderer。新系统的任务是把现有资产可靠地编排起来。

## 3. 用户最终想实现什么

用户希望在输入新项目技术要求并完成必须由人工维护的组件后，由 Agent 自动完成：

1. 解析技术要求并建立初始需求追踪数据；
2. 串行完成项目的系统设计主线；
3. 建立或补全设计对象及其追踪关系；
4. 在设计主线冻结后，按照用户人工指定的依赖和并行关系调用 `docs_spec` Prompt；
5. 多 Agent 并行生成互不依赖的 Markdown 文章片段；
6. 按 Word 文档汇总组件，一次性调用 `word_template_inserter` 填入对应 Tag；
7. 完成 DOCX 结构审计、WPS 增量渲染检查；
8. 串行提交追踪增量并发布最终文档。

目标不是“让大模型直接编写整份 Word”，而是建立一个可恢复、可审计、可并行的本地文档构建编排器。

## 4. 已对齐的关键设计决策

### 4.1 不建立新的通用文档内容模型

不推广早期 `KX_spec` 的 Document Content Model，也不要求为每份 Word 建立复杂的模板规范。

模板和 Tag 已经完成。Agent 只需要知道：

- 模板路径；
- 文档标识；
- 目标 Tag；
- 对应 Prompt 或人工组件；
- 输出路径；
- 任务依赖和并行组。

### 4.2 Prompt 直接生成 Markdown

正文主路径是：

```text
读取指定 Prompt
→ 调用大模型
→ 保存指定 Markdown
→ 确定性校验
→ 插入 Word
```

如果某个 Prompt 已经包含全部项目事实、设计信息和输出约束，则使用 `prompt_only`，不再额外注入追踪上下文。

任务输入方式应允许三种配置：

- `prompt_only`：Prompt 已完全自包含；
- `prompt_with_files`：Prompt 之外还需指定 `config` 或设计文件；
- `prompt_with_trace`：任务确实需要读取最新追踪上下文。

“提取追踪上下文”不是所有正文任务的强制步骤，而是可配置输入方式。需要注意：当前 `AGENTS.md` 仍规定部分后续设计任务必须读取追踪上下文；如果正式采用以 `prompt_only` 为主的新架构，需要同步修改项目规则，避免实现与规则冲突。

### 4.3 正文生成与追踪管理分离

建议分两次模型调用：

```text
调用一：Prompt → 只生成最终 Markdown
调用二：已验证 Markdown + 必要设计信息 → trace_delta.json
```

不得让一次输出同时混合正式 Markdown 和追踪 JSON。

### 4.4 系统设计主线完成后再并行

系统功能划分、部件边界、接口、软硬件责任和主要设计关系尚未冻结前，设计任务串行执行。

设计主线冻结后，由用户在配置中明确指定哪些任务可以并行。并行主要用于 Markdown 组件和临时追踪增量生成。

### 4.5 多 Agent 的边界

采用“一个主编排 Agent + 多个隔离 Worker Agent”。

Worker 只负责根据冻结任务包生成一个指定 Markdown 组件和可选临时追踪增量。Worker 不得：

- 修改正式 `registry.jsonl`；
- 修改正式 Word；
- 修改其他 Worker 的输出；
- 自行改变依赖关系；
- 读取任务包之外的资料；
- 自行发布最终结果。

以下步骤应串行：

- 同一 DOCX 的组件装配；
- WPS COM 导出；
- 正式追踪增量提交；
- 派生 XLSX 导出；
- 最终文档发布。

同一 Word 文档的多个 Markdown 组件可以并行生成，但必须全部完成并校验后，由主编排器一次批量填入该文档。

## 5. 推荐的目标流程

```text
技术要求 + 人工 config
        ↓
Preflight
        ↓
确定性需求入库
        ↓
串行完成系统设计主线
        ↓
设计基线确认并提交追踪关系
        ↓
根据用户配置生成任务 DAG 和并行波次
        ↓
多 Agent 生成 Markdown 和临时追踪增量
        ↓
Markdown 确定性校验及跨组件一致性检查
        ↓
按文档批量调用 word_template_inserter
        ↓
DOCX 结构审计
        ↓
WPS 增量页面检查
        ↓
串行 apply-delta 和 XLSX 导出
        ↓
发布最终 DOCX 和 release manifest
```

## 6. 建议新增的最小配置

不需要复杂文档规范，只需要三张机器配置表。

### 6.1 `config/agent/project.yaml`

保存项目标识、技术要求路径、模型配置、过程目录、并行度和审批策略。

示意：

```yaml
project_id: RSC1.AIS
project_name: AIS船舶自动识别系统

technical_requirements:
  - config/AIS船舶自动识别系统技术要求.md

execution:
  max_parallel_workers: 4
  max_retries: 2
  approval_mode: manual_design_baseline
```

### 6.2 `config/agent/documents.yaml`

保存文档标识、模板路径和正式输出名。

```yaml
documents:
  SSDD:
    template: input/templates/SSDD.docx
    output_name: RSC1.AIS.SSDD.docx
```

### 6.3 `config/agent/tasks.yaml`

保存 Prompt、Tag、依赖和并行关系。

```yaml
tasks:
  - id: system_components_ssdd
    kind: markdown_component
    phase: parallel_documents_1
    document: SSDD
    target_tag: system_components_ssdd
    prompt: docs_spec/system_components_SSDD_prompt.md
    input_mode: prompt_only
    output_name: system_components_ssdd.md
    depends_on:
      - design_baseline
    parallel_group: group_1
    generate_trace_delta: true
```

任务顺序和并行关系必须由用户配置，不让 Agent 根据 Prompt 名称自行猜测。

## 7. 建议新增的代码目录

```text
tools/document_agent/
├── __init__.py
├── __main__.py
├── cli.py
├── models.py
├── inventory.py
├── preflight.py
├── planner.py
├── scheduler.py
├── run_state.py
├── design_runner.py
├── prompt_runner.py
├── markdown_validator.py
├── trace_runner.py
├── document_builder.py
├── docx_auditor.py
├── render_qa.py
└── release.py
```

运行过程目录：

```text
process/agent_runs/<run_id>/
├── run_state.json
├── build_plan.json
├── design/
├── workers/<task_id>/
├── markdown/
├── trace_deltas/
├── intermediate/
├── qa/
└── release_manifest.json
```

## 8. 建议的 CLI

```powershell
python -m tools.document_agent inventory
python -m tools.document_agent preflight
python -m tools.document_agent plan
python -m tools.document_agent design
python -m tools.document_agent approve-design
python -m tools.document_agent generate --task <task_id>
python -m tools.document_agent generate --group <group_id>
python -m tools.document_agent assemble --document <document_id>
python -m tools.document_agent publish --document <document_id>
python -m tools.document_agent status
python -m tools.document_agent resume <run_id>
```

## 9. 运行状态机

每个任务至少记录：

```text
PENDING
→ READY
→ RUNNING
→ GENERATED
→ VALIDATED
→ ASSEMBLED
→ STRUCTURE_PASSED
→ RENDER_PASSED
→ TRACE_COMMITTED
→ PUBLISHED
```

异常状态：

```text
FAILED
BLOCKED
WAITING_APPROVAL
```

每次运行保存输入文件、Prompt、模板、设计基线、Markdown 和最终 DOCX 的 SHA-256，以支持缓存、增量重建和断点恢复。

## 10. 推荐实施顺序

### 阶段 0：清理基础状态

- 修复追踪库失效来源；
- 确认模板目录和 Tag 清单；
- 验证 WPS、Poppler、Python、Node 和现有测试。

### 阶段 1：配置和 Preflight

- 建立 `project.yaml`、`documents.yaml`、`tasks.yaml`；
- 实现模板、Tag、Prompt、人工组件、依赖 DAG 和输出冲突检查；
- Preflight 必须只读，不修改正式文件。

### 阶段 2：计划与状态机

- 生成可人工审阅的执行波次；
- 实现 `plan`、`status`、`resume`；
- 未接入模型前先跑通 Dry Run。

### 阶段 3：单 Prompt 闭环

- 调用一个 Prompt；
- 生成一个 Markdown；
- 完成 Markdown 白名单和预解析校验；
- 填入一份中间 DOCX；
- 完成结构审计和 WPS 增量检查；
- 生成并提交一次追踪增量。

### 阶段 4：系统设计主线

- 确定性需求入库；
- 串行执行人工配置的设计主线；
- 形成设计基线和临时追踪增量；
- 人工批准后冻结设计版本。

### 阶段 5：多 Agent 并行

- 主编排器根据人工配置启动并行 Worker；
- 每个 Worker 使用独立目录和冻结 Prompt；
- 支持单任务重试、断点恢复和失败隔离；
- 正式追踪提交仍串行。

### 阶段 6：全量扩展

- 将剩余 Prompt 和模板 Tag 登记到 `tasks.yaml`；
- 按文档批量装配；
- 增加跨组件术语、数字、接口和职责一致性检查；
- 建立完整回归样例和故障测试。

## 11. V1 验收标准

V1 至少应证明：

1. 用户可以查看完整 Dry Run 计划，并确认串行与并行任务；
2. 一个设计主线可以串行完成并形成有效追踪对象；
3. 至少四个独立 Markdown 任务可以并行生成；
4. 同一文档的多个组件能一次批量填入；
5. 非法 Markdown、缺 Tag、重复 Tag、缺图片等会阻断；
6. DOCX 插入后 Tag 和 SDT 外壳保留；
7. WPS 新增范围全部完成页面检查；
8. QA 失败时正式追踪库和正式输出不更新；
9. 中断后可以只继续未完成任务；
10. 输入未改变时不会重复调用模型；
11. 最终发布清单能追溯全部输入、Prompt、模板和产物哈希。

## 12. 已修复的追踪来源问题

2026-08-31 已确认 `config/six_dimension_requirements.md` 曾被有意合并到人工维护的
`config/six_dimension_requirements_LXSJ.md`。下列 6 个软件任务书六性需求对象及 8 条派生关系原先仍引用旧路径：

对应对象：

```text
REQ-SW-125
REQ-SW-126
REQ-SW-127
REQ-SW-128
REQ-SW-129
REQ-SW-130
```

对应关系：

```text
REL-0374
REL-0376
REL-0377
REL-0378
REL-0379
REL-0380
REL-0381
REL-0382
```

已通过
`process/traceability_source_path_repair_20260831/intermediate/trace_delta.json`
和 `python -m tools.traceability apply-delta` 将上述 14 条记录的 `source.path` 统一更新为
`config/six_dimension_requirements_LXSJ.md`。`source.document_code` 保持软件任务书代码
`RSC1.AIS.RW`，正文、定位符、哈希、编号和关系端点未改变。

修复后状态：

- `python -m tools.traceability validate` 通过；
- 追踪库仍为 433 个对象、596 条关系；
- 根目录新增 `pytest.ini`，将正式测试发现范围限定到 `tests/`，避免过程脚本和工具备份被误收集；
- 标准命令 `python -m pytest -q` 通过：80 项测试、10 项子测试。

## 13. 下一位 Agent 最适合从哪里开始

如果用户要求立即实现，建议严格按以下顺序：

1. 盘点实际模板目录、模板文件和全部 Tag；
2. 根据用户人工指定的任务顺序起草三张 YAML 配置；
3. 实现只读 `inventory` 和 `preflight`；
4. 实现 `plan` 和 `run_state`，先跑通不调用模型的 Dry Run；
5. 选择一个 Prompt、一个 Tag、一份 Word 做单任务端到端 PoC；
6. PoC 通过后再实现系统设计主线和多 Agent 并行。

不要一开始就批量调用所有 Prompt，也不要在运行状态、输入哈希、失败隔离和正式文件提交边界尚未完成时启动全量文档生成。
