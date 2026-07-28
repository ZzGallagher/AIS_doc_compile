# Word 模板内容插入工具

本工具将 Markdown 解析为结构化内容块，再按所选配置档填入 Word 模板。
公共内核只负责稳定能力，业务差异由配置档保留，便于后续增加公式、复杂表格、
交叉引用、书签等功能。

## 目录职责

- `markdown.py`：通用 Markdown 协议和图片路径解析。
- `controls.py`：查找 Tag、替换控件内容、样式检查和前置标题复用。
- `numbering.py`：按模板动态解析标题编号，为物化父标题下的二至五级标题建立局部真实多级编号。
- `package_io.py`：仅写回发生变化的 Word 包部件，并清理被替换的旧图片关系。
- `rendering.py`：共享的段落、行内代码、图片辅助函数。
- `profiles/generic.py`：标题、正文、图片、图题、表题和基础表格。
- `profiles/requirements.py`：既有“技术要求”章节范围、编号和专用表格版式。
- `cli.py`：统一命令行入口及两个旧脚本的兼容入口。

## 统一入口

通用控件：

```powershell
python -m tools.word_template_inserter fill `
  "输入.docx" "章节.md" "输出.docx" `
  --profile generic `
  --target-tag architecture_composition
```

需要同时限制图片宽度和高度时：

```powershell
python -m tools.word_template_inserter fill `
  "输入.docx" "章节.md" "输出.docx" `
  --profile generic `
  --target-tag function_design `
  --image-align center `
  --max-image-width-percent 65 `
  --max-image-height-inches 6.1
```

图片始终保持原始长宽比，工具只缩小超过任一上限的图片，不放大较小图片。
省略 `--max-image-height-inches` 时保持原有行为，只限制最大宽度。

技术要求配置档：

```powershell
python -m tools.word_template_inserter fill `
  "输入.docx" "技术要求.md" "输出.docx" `
  --profile requirements `
  --target-tag technical_requirements `
  --skill-root "documents-skill目录"
```

`requirements` 配置档暂时继续使用既有的 `table_geometry.py`，因此需要
`--skill-root`。不指定 `--target-tag` 时，它仍兼容旧版“需求分析”后占位控件流程。

## 兼容入口

以下脚本参数保持原用法：

- `tools/fill_markdown_content_control.py`
- `tools/insert_requirements_into_docx.py`

它们不再包含重复实现，只转发到本工具。

## Markdown 协议

- `## 标题` → `Heading 2`
- `### 标题` → `Heading 3`
- `#### 标题` → `Heading 4`
- `##### 标题` → `Heading 5`
- 普通段落 → `Normal`
- `![](图片路径)` → 行内图片
- `((图: 系统架构图))` → `标题_图`
- `[[表: 设备组成表]]` → `标题_表`
- GFM 管道表格 → Word 表格

仍兼容 `((系统架构图))` 和 `[[设备组成表]]`。建议新内容使用带 `图:` / `表:`
前缀的写法，语义明确，也能更早发现 LLM 输出中的括号误用。

### 标题层级与编号

- `generic` profile 只接受二至五级标题，标题不得跳级。
- Markdown 标题文字不得手写章节编号。
- 当目标内容控件紧跟一个“自动编号已关闭、编号已经写入可见文字”的父标题时，工具从该父标题解析编号，并基于模板现有的标题编号定义动态创建局部编号实例。
- 同一内容控件中的三级、四级、五级标题共用该编号实例。例如父标题为 `4.2` 时，标题编号依次采用 `4.2.%3`、`4.2.%3.%4`、`4.2.%3.%4.%5`。
- `generic` profile 首次生成时即建立至五级标题的完整作用域；以后在同一章节增加四级或五级标题仍复用原定义。替换内容后不再被段落引用的旧作用域编号会自动清理。
- 编号定义和实例 ID 均从目标文档动态分配，不依赖固定 `abstractNumId` 或 `numId`；重复填充会复用同一作用域定义，不累积重复编号。
- 父标题编号无法解析、编号层级与标题层级不匹配或标题发生跳级时，工具拒绝生成，避免 WPS 回退为 `1.1.1` 等错误编号。

## 扩展约定

新增业务规则时，优先增加一个 `profiles/<name>.py` 配置档，并复用公共内核；
只有多种配置档都需要的行为才下沉到公共模块。配置档至少应完成：

1. Markdown 内容块解析或预处理。
2. Word 元素生成。
3. 输出后的结构、文本、样式和关系校验。

统一入口默认拒绝覆盖已有输出，只有显式提供 `--overwrite` 才会覆盖。
