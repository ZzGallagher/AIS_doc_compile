# Word 模板内容插入工具

本工具将 Markdown 解析为结构化内容块，再按所选配置档填入 Word 模板。
公共内核只负责稳定能力，业务差异由配置档保留，便于后续增加公式、复杂表格、
交叉引用、书签等功能。

## 目录职责

- `markdown.py`：通用 Markdown 协议和图片路径解析。
- `controls.py`：查找 Tag、替换控件内容、样式检查和前置标题复用。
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
- 普通段落 → `Normal`
- `![](图片路径)` → 行内图片
- `((图: 系统架构图))` → `标题_图`
- `[[表: 设备组成表]]` → `标题_表`
- GFM 管道表格 → Word 表格

仍兼容 `((系统架构图))` 和 `[[设备组成表]]`。建议新内容使用带 `图:` / `表:`
前缀的写法，语义明确，也能更早发现 LLM 输出中的括号误用。

## 扩展约定

新增业务规则时，优先增加一个 `profiles/<name>.py` 配置档，并复用公共内核；
只有多种配置档都需要的行为才下沉到公共模块。配置档至少应完成：

1. Markdown 内容块解析或预处理。
2. Word 元素生成。
3. 输出后的结构、文本、样式和关系校验。

统一入口默认拒绝覆盖已有输出，只有显式提供 `--overwrite` 才会覆盖。
