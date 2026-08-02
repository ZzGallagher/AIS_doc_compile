# AIS 文档编制项目

本项目用于 AIS 船舶自动识别系统技术文档的资料管理、全周期追踪、Word 模板填充和版式复核。
项目中的正式文档内容只能依据受控原文、批准数据和 `process/` 中已有的实现资料组织，不能用行业惯例补造项目事实。

## 目录结构

- `input/`：原始技术资料、受控输入和 Word 模板。
- `config/`：可复用的受控资料、任务配置、表格材料和追踪库。
- `process/<任务>/`：单项任务的 Markdown、图件、临时 DOCX、追踪增量和 QA 结果。
  - `markdown/`：待插入或已审阅的受控 Markdown。
  - `diagrams/`：图件规格、Mermaid 源码、PNG 和可编辑源文件。
  - `intermediate/`：审计和渲染前使用的中间文档及追踪上下文。
  - `qa/`：结构审计、页面定位和其他任务级检查结果。
- `output/`：最终交付文档或明确生成的独立输出；不要放临时 PDF、PNG 或中间 DOCX。
- `docs_spec/`：章节级任务提示词和 Markdown 输出合同。
- `tools/`：追踪库、Word 内容插入、Tag 扫描和其他通用工具。
- `scripts/`：WPS、PowerShell 和构建脚本。
- `tests/`：自动化测试。
- `tmp/pdfs/`：WPS 导出的 PDF 和逐页 PNG 等内部渲染 QA 文件。
- `455海图/`：既有电子海图项目资料，作为独立历史业务目录保留。

根目录的 `体系审核文档之间依赖关系.xlsm` 及同类旧文档依赖表属于人工维护资料，不是全周期追踪库输入，工具和 AI 任务不得读取、迁移、校验或更新它们。

## 资料与追踪规则

`config/traceability/registry.jsonl` 是需求、设计、研制、调试和测试对象及其关系的唯一可信来源。
`config/traceability/AIS全周期追踪矩阵.xlsx` 只是由 JSONL 生成的人工评审视图，不得反向修改 JSONL。
评审工作簿中的“关系”页使用“起点编号/终点编号”并显示方向语义；“文档关系”页由
`config/traceability/需求追踪关系.md` 确定性读取，用于表达后续文档链，不反向写入 JSONL。

后续设计、研制、调试或测试任务开始前，先校验追踪库并读取对应阶段上下文：

```powershell
python -m tools.traceability validate

python -m tools.traceability context `
  --stage software-design `
  --output ".\process\<任务>\intermediate\trace_context.json"
```

可用阶段包括 `requirements`、`function-design`、`performance-design`、`interface-design`、
`software-design`、`development`、`debugging` 和 `testing`。没有稳定对象编号时读取完整阶段上下文；
已有编号时再用 `--id`、`--object-type`、`--document-code` 或 `--source-path` 缩小范围，不把关键词查询作为默认入口。

AI 生成正文时同时生成临时追踪增量，但不得直接编辑 `registry.jsonl`、自行指定正式编号或把内部编号写入正文。
Word 内容只有在事实检查、Markdown 预解析、DOCX 结构审计和新增范围渲染检查全部通过后，才能提交增量：

```powershell
python -m tools.traceability apply-delta `
  ".\process\<任务>\intermediate\trace_delta.json" `
  --node "<Node.js 路径>" `
  --node-modules "<artifact-tool 所在 node_modules 路径>"

python -m tools.traceability export-xlsx `
  --node "<Node.js 路径>" `
  --node-modules "<artifact-tool 所在 node_modules 路径>"
```

`audit` 用于查看覆盖缺口和孤项；它允许项目处于尚未完成的阶段，不等同于 `validate` 失败：

```powershell
python -m tools.traceability audit `
  --output ".\process\traceability\reports\audit.json"
```

更多数据模型、增量格式和导出规则见 [`tools/traceability/README.md`](tools/traceability/README.md)。

## 设计文档生成入口

设计类正文请求的最小输入是：

1. 目标 DOCX；
2. 目标章节 Tag；
3. 需要生成的设计内容。

完整流程由任务执行者补齐：唯一定位 DOCX 和适用的富文本 Tag，读取追踪上下文，按 `docs_spec/` 和 `process/` 资料生成受控 Markdown 及独立追踪增量，预解析并检查事实，写入独立中间 DOCX，完成结构审计和新增页范围的 WPS 渲染检查，最后才提交追踪增量并更新派生 XLSX。

默认不覆盖目标文档。AI 任务的中间文件应放在 `process/<任务>/intermediate/`，不要在审计前直接替换 `input/` 或 `output/` 中的文件。
详细工作约束见 [`AGENTS.md`](AGENTS.md)，Markdown 合同见 [`docs_spec/LLM多段正文Markdown生成全局约束.md`](docs_spec/LLM多段正文Markdown生成全局约束.md)。

## 常用工具

### 1. 查找 Word 内容控件 Tag

```powershell
python -m tools.docx_tag_scanner architecture_composition `
  --root ".\input" `
  --matches-only
```

需要脚本处理时追加 `--json`。工具按 Tag 精确匹配，并递归扫描目标目录中的 `.docx`。

### 2. 填充 Word 或 Markdown 材料

统一入口只接受两类材料：纯文字或纯表格 `.docx`，以及受控 `.md` / `.markdown`。
建议显式指定中间输出路径：

```powershell
python -m tools.word_template_inserter fill `
  ".\input\template.docx" `
  ".\process\<任务>\markdown\章节内容.md" `
  ".\process\<任务>\intermediate\章节已填充.docx" `
  --target-tag architecture_composition
```

人工 Word 材料使用相同命令：

```powershell
python -m tools.word_template_inserter fill `
  ".\input\template.docx" `
  ".\config\reference_standards.docx" `
  ".\process\<任务>\intermediate\章节已填充.docx" `
  --target-tag reference_standards
```

统一入口也支持重复指定 `--target-doc`、`--material-file` 的批量模式，以及用 `--target-dir` 递归查找包含 Tag 的 DOCX。
省略输出路径时会原地替换目标文件；显式输出路径默认不覆盖已有文件，确需覆盖时才使用 `--overwrite`。

可视化入口：

```powershell
python -m tools.word_template_inserter.gui
```

安装 PyInstaller 后可使用 `scripts\build_word_template_inserter.ps1` 构建 `tools\word_template_inserter\dist_V2.05\Word_Template_Inserter_V2.05.exe`。
完整参数和批量行为见 [`tools/word_template_inserter/README.md`](tools/word_template_inserter/README.md)。

### 3. 填充封面等纯文字 Tag

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input\封面 - 副本.docx" `
  -JsonPath ".\config\cover_data.json" `
  -OutputPath ".\output\封面_已填充.docx"
```

JSON 属性名必须与内容控件 Tag 完全一致，属性值必须是单行字符串。同一 Tag 出现多次时会全部填充。
也可以双击 `tools\tag_text_filler\run_fill_tag_text.cmd`，交互式选择一个或多个文件。
详细约束见 [`tools/tag_text_filler/README.md`](tools/tag_text_filler/README.md)。

### 4. 插入引用标准表

```powershell
cscript.exe //nologo //E:JScript ".\scripts\insert_reference_standards.js" `
  ".\input\目标文档.docx" `
  ".\config\reference_standards.docx" `
  ".\process\<任务>\intermediate\目标文档_已插入标准表.docx"
```

脚本默认不覆盖目标文档；省略路径时使用脚本内置的项目默认路径。

## 受控 Markdown 约定

`word_template_inserter` 支持标题、普通段落、项目内本地图片、图题、表题和基础 GFM 管道表格：

- `#` 至 `#####` 标题 → Word `Heading 1` 至 `Heading 5`；
- 普通段落 → Word `Normal`；
- `![](相对图片路径)` → 行内图片；
- `((图: 系统架构图))` → 图题；
- `[[表: 设备组成表]]` → 表题；
- 管道表格 → Word 表格。

生成正文默认使用 UTF-8，不手写章节编号，不输出追踪编号。图片只能使用任务明确允许的项目内路径，并且图题紧跟图片；表题通常放在表格之前。
列表、代码块、链接、HTML、公式、Mermaid 等不属于当前 Markdown 合同，除非同时扩展解析器、输出审计和全局合同。

## Word 渲染与增量 QA

项目统一使用 WPS Writer 只读导出 PDF，不保存源 DOCX，也不默认使用 LibreOffice 或 Microsoft Word 做最终视觉验证：

```powershell
cscript.exe //nologo //E:JScript `
  ".\scripts\wps_export_pdf.js" `
  ".\process\<任务>\intermediate\章节已填充.docx" `
  ".\tmp\pdfs\<任务>\章节已填充-wps.pdf"
```

随后用 Poppler 的 `pdfinfo.exe` 确认页数，用 `pdftoppm.exe -png -r 200` 生成逐页 PNG，并核对 PNG 数量与 PDF 页数一致。
只检查本次新增内容所在页：确认新增标题、正文、表格、图片、图题和分页无裁切、重叠、缺失或异常；不要把范围外既有页面当作本次任务结果报告。
WPS 脚本拒绝覆盖已有 PDF，因此重复检查时只清理或更换 `tmp/pdfs/` 下明确的中间文件。

## 兼容与停用入口

- `tools/fill_markdown_content_control.py`：保留用于兼容既有 Markdown 命令；新任务优先使用 `python -m tools.word_template_inserter fill`。
- `tools/insert_requirements_into_docx.py` 及 `requirements` Markdown 配置档：已停用。人工技术要求、合同条款和引用标准表应先整理为符合规则的纯文字或纯表格 DOCX，再走 Word 材料直拷路径。
- 修改 Markdown 解析或 Word 渲染能力时，必须同步更新全局 Markdown 合同，并完成解析、插入、结构审计和渲染兼容性验证。

## 自动化测试

```powershell
python -m pytest -q
```
