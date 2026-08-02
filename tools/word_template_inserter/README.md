# Word 模板内容插入工具

本工具只接受两类内容材料，并按材料扩展名自动选择处理路径：

1. 人工 Word 材料（`.docx`）：纯文字或纯表格，直接复制到目标 Tag 控件。
2. LLM Markdown 材料（`.md` / `.markdown`）：解析受控结构，映射为目标模板样式后写入目标 Tag 控件。

两类材料都要求目标 Tag 至少出现一次，并且每个同名控件都属于可容纳块级内容的富文本区域控件；批量模式会填充全部同名控件。
填充后保留内容控件、Tag 和 SDT 外壳。统一入口省略输出参数时，默认原地替换目标 DOCX；
需要保留原文件时，请使用第三个输出路径或 `--output-dir`。目标被 Word/WPS 占用时会弹出重试/取消提示，
关闭占用程序后点击“重试”即可继续覆盖。

## 目录职责

- `word.py`：校验并直接复制人工 Word 纯文字或纯表格材料。
- `markdown.py`：受控 Markdown 协议和图片路径解析。
- `controls.py`：查找 Tag、校验富文本控件、替换控件内容和前置标题复用。
- `numbering.py`：根据模板动态解析标题编号，复用模板一级标题编号或建立局部真实多级编号。
- `package_io.py`：仅写回发生变化的 Word 包部件，并清理被替换的旧图片关系。
- `rendering.py`：共享的段落和图片辅助函数。
- `profiles/generic.py`：Markdown 标题、正文、图片、图题、表题和基础表格的样式映射。
- `cli.py`：统一命令行入口和旧 Markdown 脚本的兼容入口。
- `service.py`：提供 GUI 使用的结构化预览、执行、进度和取消接口。
- `gui.py`：Tkinter 可视化入口，覆盖单文件、批量和目录模式。

## 统一入口

默认情况下直接替换每个目标 DOCX。需要保留原文件时，请使用 `--output-dir` 或显式输出路径。
目标文件被 Word/WPS 占用时会弹出重试/取消提示；关闭文件后点击“重试”即可继续覆盖。

统一 `fill` 默认支持批量模式：每个目标文件分别按 Tag 交集填充。内容文件默认按“文件名（不含扩展名）= Tag”匹配，例如
`reference_standards.docx` 填入 `reference_standards`；目标文档不存在该 Tag 时只跳过该材料，不影响同批次其他目标继续执行。
同一目标文档中重复出现的 Tag 会填充全部同名富文本控件。批量 JSON 的 `target_reports` 和屏幕摘要会分别列出每个目标已填充材料、控件数量及未匹配材料；屏幕摘要还会列出填充后仍为空的 Tag 控件。
屏幕摘要按目标文档分段输出“插入成功”“未找到”“仍为空的 Tag 控件”，每项均列出名称。直接在终端运行时默认显示该摘要；将输出重定向或通过管道交给脚本时，标准输出保留 JSON，便于机器读取。
批量 JSON 的每个 `target_reports` 项还包含 `empty_tag_controls`，其中记录填充完成后仍为空的 Tag 及控件数量。
显式指定 `--target-tag` 时，顺序与内容文件一一对应；显式 Tag 在某个目标中不存在时同样跳过。单目标、单材料仍可使用原来的位置参数。

批量填充两个目标文件和两个 Tag 对应的材料：

```powershell
python -m tools.word_template_inserter fill `
  --target-doc ".\模板A.docx" `
  --target-doc ".\模板B.docx" `
  --material-file ".\reference_standards.docx" `
  --material-file ".\risk_management_team.docx"
```

显式指定 Tag 时，顺序与内容文件一一对应：

```powershell
python -m tools.word_template_inserter fill `
  --target-doc ".\模板A.docx" `
  --material-file ".\内容甲.md" `
  --material-file ".\内容乙.docx" `
  --target-tag tag_a `
  --target-tag tag_b
```

批量模式默认原地更新每个目标文件；需要生成独立文件时可用 `--output-dir` 指定目录。
显式输出路径默认不覆盖已有文件，只有明确传入 `--overwrite` 才会覆盖。

如果只记得某个材料文件、但不确定哪些文档包含对应 Tag，可以使用目录模式：

```powershell
python -m tools.word_template_inserter fill `
  --target-dir ".\config" `
  --material-file ".\config\review_list.docx"
```

目录模式会递归扫描目录及子目录中的 `.docx` 文件，排除材料文件本身和 `~$` 开头的 Word 临时文件，默认原地替换所有包含该 Tag 的文档。
终端只列出实际修改的文档并汇总扫描、未匹配和失败数量；单个文档失败不会阻止其他文档继续处理。使用 `--output-dir` 时会保留目标相对目录结构。

## 可视化入口与 EXE

开发环境可直接启动 Tkinter 界面：

```powershell
python -m tools.word_template_inserter.gui
```

界面支持三种填充模式、执行前预览、确认后填充、后台进度、取消任务和结果列表。默认原地替换；勾选输出目录后生成独立副本。

如果当前 Python 环境已安装 PyInstaller，可构建单文件 Windows EXE：

```powershell
PowerShell -ExecutionPolicy Bypass -File .\scripts\build_word_template_inserter.ps1
```

当前版本生成文件为 `dist_V2.05\Word_Template_Inserter_V2.05.exe`。CLI 入口仍保持不变；以后发布新版本时同步更新发布目录、EXE 文件名和快捷方式名称。

### 人工 Word 材料

纯文字材料：

```powershell
python -m tools.word_template_inserter fill `
  "输入模板.docx" "人工正文.docx" `
  --target-tag body_content
```

纯表格材料使用相同命令：

```powershell
python -m tools.word_template_inserter fill `
  "输入模板.docx" "人工表格.docx" `
  --target-tag reference_table
```

例如输入模板为 `风险管理计划.docx` 且省略输出参数时，工具会直接更新该文件。

如需指定其他输出位置，仍可把输出 DOCX 作为第三个路径参数：

```powershell
python -m tools.word_template_inserter fill `
  "输入模板.docx" "人工表格.docx" "自定义输出.docx" `
  --target-tag reference_table
```

Word 材料规则：

- 材料中的段落、字符和表格样式按样式名称匹配到目标模板，不直接复用材料文档的内部样式 ID；目标模板中的同名样式定义作为最终格式来源。
- 对材料中未显式写入段落样式、但实际继承正文样式的段落，工具会将其有效样式显式写入后再插入，避免继承目标模板的默认正文样式。
- 纯文字材料只能包含顶层段落，所有段落有且仅有一种正文段落样式。
- 纯表格材料只能包含一个或多个顶层表格；空的顶层段落会忽略。
- 同一材料中同时出现可见正文段落和表格时拒绝填充。
- 段落、运行、表格、单元格、合并和直接格式按 OOXML 复制，不经过 Markdown 重建。
- 材料引用的段落、字符和表格样式必须已存在于目标模板。
- 普通 Word 自动编号会连同其 `abstractNum`、`num` 和层级定义迁移到目标文档，
  并动态重映射 `abstractNumId`、`numId`、`nsid` 和 `tmpl`，不复用源文件固定 ID。
- 书签是不可见导航元数据；为避免跨片段书签不完整或 ID 冲突，复制时移除
  `bookmarkStart` / `bookmarkEnd`，不改变可见文字和表格内容。
- 图片、超链接、图片项目符号、公式、脚注、批注、嵌套内容控件、OLE 等
  其他带关系或跨部件依赖的对象仍会在写入前被拒绝。

### LLM Markdown 材料

```powershell
python -m tools.word_template_inserter fill `
  "输入模板.docx" "LLM章节.md" `
  --target-tag architecture_composition
```

旧命令中的 `--profile generic` 仍可使用，但已不再需要。需要同时限制图片宽度和
高度时：

```powershell
python -m tools.word_template_inserter fill `
  "输入模板.docx" "LLM章节.md" `
  --target-tag function_design `
  --image-align center `
  --max-image-width-percent 65 `
  --max-image-height-inches 6.1
```

图片始终保持原始长宽比，只缩小超过任一上限的图片，不放大小图片。

## Markdown 协议

- `## 标题` → `Heading 2`
- `# 标题` → `Heading 1`
- `### 标题` → `Heading 3`
- `#### 标题` → `Heading 4`
- `##### 标题` → `Heading 5`
- 普通段落 → `Normal`
- `![](图片路径)` → 行内图片
- `((图: 系统架构图))` → `标题_图`
- `[[表: 设备组成表]]` → `标题_表`
- GFM 管道表格 → Word 表格
- GFM 管道表格表头单元格中的成对 `**文字**` → Word 加粗文字；数据行和其他内容保持普通样式。

Markdown 生成约束要求表头每个单元格都使用非空、成对的 ASCII `**` 标记；表头以外不得使用粗体标记。
工具仍只在表格单元格识别 `**文字**`，未闭合或空标记按原文字保留；该语法不适用于正文、标题、表题、图题或图片，也不支持 `__文字__`、嵌套或跨单元格加粗。

仍兼容 `((系统架构图))` 和 `[[设备组成表]]`。新内容建议使用带
`图:` / `表:` 前缀的写法。完整生成约束见
`docs_spec/LLM多段正文Markdown生成全局约束.md`。

### 标题层级与编号

- Markdown 只接受一至五级标题，标题不得跳级或手写章节编号。
- 工具支持自动编号父标题和“编号已经写入可见文字”的兼容父标题。
- 当 Markdown 首个标题为一级标题时，工具复用模板现有 Heading 1 至 Heading 5
  多级编号实例，使插入标题接续控件前后的模板标题。
- 当 Markdown 首个标题为二级至五级标题时，工具根据父标题实际章节号创建或复用
  隔离的局部编号实例。
- 同一控件中的一级至五级标题共用当前选定的编号实例。
- 内容控件的 alias 只是控件标识，不参与标题文字或章节编号解析。
- 编号定义、实例 ID、`nsid` 和 `tmpl` 都从目标文档动态分配，不使用固定 ID。
- 结构审计拒绝缺失段落级编号、`numId=0`、错误层级和错误编号定义。

## 已停用的旧入口

`tools/insert_requirements_into_docx.py` 及 `requirements` Markdown 配置档已停用。
人工提供的技术要求、合同条款、引用标准表等确定性内容应先形成符合本说明的
纯文字或纯表格 DOCX，再走 Word 材料直拷路径，不得转换成第三种 Markdown 方言。

`tools/fill_markdown_content_control.py` 继续兼容既有 Markdown 命令。

### 文件名省略扩展名与重名处理

目标文件和内容材料的扩展名可以省略。工具会分别尝试补全目标 Word 的 `.docx`，以及材料的 `.docx`、`.md` 或 `.markdown`。例如：

```powershell
python -m tools.word_template_inserter fill `
  ".\模板A" `
  ".\body_slot" `
  --target-tag body_slot
```

如果省略扩展名后匹配到多个文件，或同一批次中出现去掉扩展名后相同的文件名，工具会跳过该文件，不影响其他可唯一确定的文件继续执行；命令结束时会打印跳过清单，批量 JSON 结果也会包含 `skipped_duplicates`。

## 扩展边界

项目材料类型固定为 Word 与 Markdown 两种。扩展能力时：

1. 人工内容的新增能力在 `word.py` 内扩展，并同时处理所有跨部件关系。
2. LLM 结构的新增能力同步扩展 Markdown parser、renderer、输出审计和全局 Markdown 合同。
3. 不新增第三种材料格式或业务专用 Markdown profile。
