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
- `config/traceability/AIS全周期追踪矩阵.xlsx`：从 JSONL 自动生成的只读评审视图，与追踪主库同目录保存。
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
`word_template_inserter` 的 Markdown 材料路径写入新 DOCX，再执行结构审计、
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

通用 JSON → 纯文本 Tag 填充工具：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input" `
  -JsonPath ".\config\cover_data.json" `
  -TargetTag "doc_no", "version" `
  -OutputPath ".\output"
```

`-InputPath` 可指定一个文件、多个文件或一个目录；目录模式处理根层全部
`.docx`，不递归子目录。也可以双击
`tools\tag_text_filler\run_fill_tag_text.cmd`，使用文件多选窗口或按提示输入
路径。`-TargetTag` 可限制本次只修改指定 Tag；省略时处理 JSON 中的全部
Tag。JSON 属性名即内容控件 Tag，详细约束与可选参数见
`tools/tag_text_filler/README.md`。

插入引用标准表：

```powershell
cscript.exe //nologo //E:JScript ".\scripts\insert_reference_standards.js"
```

将 LLM Markdown 填入富文本内容控件（统一入口）：

```powershell
python -m tools.word_template_inserter fill `
  ".\output\输入文档.docx" `
  ".\input\章节内容.md" `
  --target-tag architecture_composition
```

将人工 Word 纯文字或纯表格材料直接填入富文本内容控件：

```powershell
python -m tools.word_template_inserter fill `
  ".\output\输入文档.docx" `
  ".\input\人工内容.docx" `
  --target-tag technical_requirements
```

工具只接受上述 Word 与 Markdown 两类材料。旧
`tools/fill_markdown_content_control.py` 继续兼容 Markdown 命令；文件名参数可以省略 `.docx`、`.md` 或 `.markdown` 后缀。若省略后匹配到多个文件，或批次内出现去掉扩展名后同名的文件，工具会跳过冲突项并在结束时打印清单，其他唯一文件照常执行。
`tools/insert_requirements_into_docx.py` 和 `requirements` Markdown 配置档已停用。
统一入口省略输出参数时，默认直接替换目标 DOCX；需要保留原文件时，可使用第三个路径参数或
`--output-dir` 指定新输出位置。多个目标文件和多个内容文件可分别重复指定
`--target-doc` 与 `--material-file`，材料文件名（不含扩展名）默认映射为 Tag。
批量填充按每个目标文档的 Tag 交集执行：目标不存在的材料会跳过并进入该目标的匹配报告；重复 Tag 控件会全部填充。直接在终端运行时按目标文档分段列出插入成功、未找到和填充后仍为空的 Tag 控件；重定向或管道输出时保留 JSON。

如果只知道一个材料文件而不清楚哪些文档包含对应 Tag，可使用 `--target-dir` 递归扫描指定目录下的所有 `.docx` 文件；工具会自动填充所有匹配文档并只列出实际修改的文件：

```powershell
python -m tools.word_template_inserter fill `
  --target-dir ".\config" `
  --material-file ".\config\review_list.docx"
```

也可以直接启动可视化入口：

```powershell
python -m tools.word_template_inserter.gui
```

GUI 支持单文件、多文件批量和目录自动检索三种模式，填充前会先预览匹配结果。安装 PyInstaller 后可执行
`scripts\build_word_template_inserter.ps1` 构建单文件 `dist\Word_Template_Inserter.exe`。

受控 Markdown 默认映射：

- `# 标题` → Word `Heading 1`。
- `## 标题` → Word `Heading 2`。
- `### 标题` → Word `Heading 3`。
- `#### 标题` → Word `Heading 4`。
- `##### 标题` → Word `Heading 5`。
- 普通段落 → Word `Normal`。
- `![](相对路径或 file:///绝对路径)` → Word 行内图片。
- `((图: 系统架构图))` → Word `标题_图`；兼容原写法 `((系统架构图))`。
- `[[表: 设备组成表]]` → Word `标题_表`；兼容原写法 `[[设备组成表]]`。

图题应放在图片之后，表题应放在表格之前。如果内容控件前已经存在与
Markdown 首个标题完全相同的对应 Heading 样式，脚本会复用该标题，避免重复。
一至五级标题不得跳级，也不得在 Markdown 标题文字中手写章节编号。首个标题为
一级标题时，工具复用模板 Heading 1 至 Heading 5 的共享多级编号，使插入内容接续
控件前后的模板标题；内容控件 alias 只是定位标识，不参与标题或编号解析。首个标题
为二级至五级时，工具会从父标题解析编号，并为其下标题建立同一套局部真实多级编号。

统一入口省略输出路径时默认原地替换目标文件；如需保留原文件，请显式指定输出路径或 `--output-dir`。
