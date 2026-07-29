# AIS 国标审核文件目录说明

## 目录结构

- `input/`：待处理的原始文档、文档模板和输入资料。
- `output/`：脚本生成的文档结果。
- `scripts/`：WPS 外部 JavaScript、PowerShell 等操作脚本。
- `config/`：项目 JSON 数据、引用标准表等可复用配置资源。
- `process/`：LLM 生成的结构化 Markdown、技术图源文件及各处理步骤的中间产物。
- `docs_spec/`：每个需要撰写的技术文档单独的说明文件。
- `455海图/`：原有业务子目录，保持不变。
- `.qa/`：打印渲染和版式检查产生的内部文件，已加入 Git 忽略。

## 全周期追踪库

- `config/traceability/registry.jsonl`：需求、设计、研制、调试和测试追踪主数据。
- `process/traceability/reports/AIS全周期追踪矩阵.xlsx`：从 JSONL 自动生成的只读评审视图。
- `tools/traceability/`：上下文读取、校验、审计、增量提交和 XLSX 导出工具。

后续 AI 生成任务必须先读取相关追踪上下文：

```powershell
python -m tools.traceability context `
  --stage software-design `
  --output "process/<任务>/intermediate/trace_context.json"
```

无稳定对象编号时默认读取完整阶段上下文；已有稳定编号时可用 `--id` 缩小范围，
不以关键词过滤作为默认入口。生成和校验完成后，通过 `apply-delta` 提交追踪增量。
内部对象编号不写入正式 Markdown 或 Word 正文。完整用法见
`tools/traceability/README.md`。

旧《文档依赖关系.xlsx》为独立人工维护文件，不属于本追踪工具范围。

## 三要素设计文档生成入口

后续设计类正文请求只需说明：

1. 目标 DOCX；
2. 目标章节 Tag；
3. 需要生成的设计内容。

AI 默认完成其余工作：确认目标文件与 Tag 唯一且适用，校验 JSONL 并提取当前
阶段需求和已完成追踪项，读取相关 `docs_spec/` 与 `process/` 资料，生成受控
Markdown 和独立追踪增量，完成 Markdown 预解析与事实检查，使用
`word_template_inserter` 的 `generic` profile 写入新 DOCX，再执行结构审计、
WPS 只读导出和新增页范围的增量渲染检查。全部通过后才提交追踪增量并更新派生
XLSX。

正常流程不读取 XLSX，也不重复通读整份技术要求；追踪上下文不足、来源失效、
校验失败或资料冲突时，才按来源定位回查受控技术要求原文。默认生成独立输出，
不覆盖目标文档。完整执行规则见 `AGENTS.md`，Markdown 输出合同见
`docs_spec/LLM多段正文Markdown生成全局约束.md`。

## 默认运行方式

填充封面：

```powershell
cscript.exe //nologo //E:JScript ".\scripts\wps_fill_cover_from_json.js"
```

插入引用标准表：

```powershell
cscript.exe //nologo //E:JScript ".\scripts\insert_reference_standards.js"
```

将 Markdown 填入富文本内容控件（统一入口）：

```powershell
python -m tools.word_template_inserter fill `
  ".\output\输入文档.docx" `
  ".\input\章节内容.md" `
  ".\output\填充结果.docx" `
  --profile generic `
  --target-tag architecture_composition
```

原来的 `tools/fill_markdown_content_control.py` 和
`tools/insert_requirements_into_docx.py` 已保留为兼容入口，现有调用命令无需立即修改。
新功能统一在 `tools/word_template_inserter/` 内扩展。

受控 Markdown 默认映射：

- `## 标题` → Word `Heading 2`。
- `### 标题` → Word `Heading 3`。
- `#### 标题` → Word `Heading 4`。
- `##### 标题` → Word `Heading 5`。
- 普通段落 → Word `Normal`。
- `![](相对路径或 file:///绝对路径)` → Word 行内图片。
- `((图: 系统架构图))` → Word `标题_图`；兼容原写法 `((系统架构图))`。
- `[[表: 设备组成表]]` → Word `标题_表`；兼容原写法 `[[设备组成表]]`。

图题应放在图片之后，表题应放在表格之前。如果内容控件前已经存在与
Markdown 首个二级标题完全相同的 `Heading 2`，脚本会复用该标题，避免重复。
二至五级标题不得跳级，也不得在 Markdown 标题文字中手写章节编号。内容控件
位于已经物化显示编号的父标题之后时，工具会从父标题解析编号，并为其下的
三级、四级、五级标题建立同一套局部真实多级编号。

默认不覆盖已有输出；需要明确覆盖时，在统一入口追加 `--overwrite`。
