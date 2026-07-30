# AIS 国标审核文件自动化项目交接说明

> 面向完全没有对话上下文的新 Agent。
> 工作区：`D:\Project\AIS国标审核文件`
> 交接日期：2026-07-28

## 1. 项目目标

本项目不是让 LLM 直接编辑整份 Word，而是建立一条可重复、可审核的文档生产链：

```text
人工维护的固定输入（config）
        +
LLM 生成的结构化 Markdown（process）
        +
技术mermaid绘图生成的图件（process）
        ↓
Word 模板内容控件填充工具
        ↓
更新目录、结构审计、页面渲染
        ↓
最终 DOCX（output）
```

当前重点文档是 AIS 船舶自动识别系统投标技术方案。

## 2. 已确定的目录约定

```text
AIS国标审核文件/
├── config/                         # 人工维护的固定输入
│   ├── reference_standards.docx
│   └── technical_requirements.md
├── process/                        # 新增的过程文件根目录
│   └── ais_bid_solution_test/
│       ├── markdown/               # LLM 生成的结构化 Markdown
│       ├── diagrams/               # JSON、Mermaid、PNG、draw.io
│       ├── intermediate/           # 各步骤的中间 DOCX
│       └── qa/                     # PDF、逐页 PNG、测试报告
├── output/                         # 最终 DOCX
├── scripts/                        # WPS 自动化脚本
└── tools/
    └── word_template_inserter/     # Markdown → Word 模板统一工具
```

固定输入放 `config`，LLM 产物和技术图放 `process`，最终文档放 `output`。

目前以下三个技术要求文件内容完全一致，SHA256 均为
`1EB2394FB6C1173961EA05E6FC5DB6A48675BC8E8336A11174F27EDB2BF6EC97`：

- `config/technical_requirements.md`（当前自动化流程建议使用）
- `config/AIS船舶自动识别系统技术要求.md`
- `input/AIS船舶自动识别系统技术要求.md`

不要自行删除重复文件；待用户决定最终命名。

## 3. Word 模板及目标内容控件

本次测试模板：

```text
output/4.RSC1.AIS.FB_AIS船舶自动识别系统_投标技术方案_test.docx
```

三个目标富文本内容控件 Tag：

| Tag | 内容来源 | 插入方式 |
|---|---|---|
| `reference_standards` | `config/reference_standards.docx` | 保留源 Word 表格格式 |
| `technical_requirements` | `config/technical_requirements.md` | requirements 配置档 |
| `architecture_composition` | `process/.../architecture_composition.md` | generic 配置档 |

三个控件填充后仍会保留，可以重复填充。

## 4. Markdown → Word 映射协议

通用配置档目前支持：

| Markdown | Word |
|---|---|
| `## 二级标题` | `Heading 2` |
| `### 三级标题` | `Heading 3` |
| 普通段落 | `Normal` |
| `![](图片路径)` | 行内图片 |
| `((图: 系统架构图))` | `标题_图` |
| `[[表: 设备组成表]]` | `标题_表` |
| GFM 管道表格 | Word 表格 |

兼容旧写法 `((系统架构图))` 和 `[[设备组成表]]`，但新内容应优先使用
带 `图:` / `表:` 的显式写法。

图片应使用相对于 Markdown 文件的路径。不要继续引用
`C:\Users\...\Temp\...` 临时图片。

若 Markdown 的首个标题与内容控件前已经存在的同级同名标题完全一致，
generic 配置档默认复用模板标题，避免重复插入。

## 5. 已完成的多文件工具

工具目录：

```text
tools/word_template_inserter/
```

主要模块：

- `controls.py`：按 Tag 查找和替换内容控件、样式校验、前置标题复用。
- `package_io.py`：定向写回 OOXML 部件、清理被替换的旧图片关系。
- `markdown.py`：通用 Markdown 和图片路径解析。
- `rendering.py`：段落、行内代码、图片等公共渲染函数。
- `profiles/generic.py`：标题、正文、图片、图题、表题、基础表格。
- `profiles/requirements.py`：技术要求章节截取、列表编号、标题编号和专用表格。
- `cli.py`：统一入口和旧脚本兼容入口。

统一命令：

```powershell
python -m tools.word_template_inserter fill `
  "输入.docx" "章节.md" "输出.docx" `
  --profile generic `
  --target-tag architecture_composition
```

技术要求：

```powershell
python -m tools.word_template_inserter fill `
  "输入.docx" "config\technical_requirements.md" "输出.docx" `
  --profile requirements `
  --target-tag technical_requirements `
  --skill-root "C:\Users\Zz\.codex\plugins\cache\openai-primary-runtime\documents\26.727.11326\skills\documents"
```

统一入口默认不覆盖现有输出；明确需要覆盖时追加 `--overwrite`。

两个旧入口已经改为薄兼容包装器，原命令仍可使用：

- `tools/fill_markdown_content_control.py`
- `tools/insert_requirements_into_docx.py`

## 6. 引用标准表插入

引用标准不是 Markdown 重建，而是保留人工排好的 Word 表格：

```powershell
cscript.exe //nologo //E:JScript `
  "scripts\insert_reference_standards.js" `
  "目标.docx" `
  "config\reference_standards.docx" `
  "输出.docx"
```

该脚本使用 WPS COM（`kwps.Application`），把源文档唯一表格的
`FormattedText` 填入 `reference_standards`，并检查行列数及文本。

本次源表测试结果：39 行 × 4 列。

## 7. 技术mermaid绘图

可用技能：

```text
C:\Users\Zz\.codex\skills\draw-technical-mermaid
```

本次生成的架构图产物：

```text
process/ais_bid_solution_test/diagrams/
├── ais-system-architecture.json
├── ais-system-architecture.mmd
├── ais-system-architecture.png
└── ais-system-architecture.drawio
```

JSON 是结构化源，PNG 用于 Word，Mermaid 和 draw.io 用于审阅、修改。

架构 Markdown：

```text
process/ais_bid_solution_test/markdown/architecture_composition.md
```

其中图片路径为：

```markdown
![AIS船舶自动识别系统架构](../diagrams/ais-system-architecture.png)

((图: 系统架构图))
```

## 8. 已跑通的端到端测试

过程目录：

```text
process/ais_bid_solution_test/
```

执行顺序：

1. test Word → 插入引用标准 → `intermediate/01_reference_standards.docx`
2. 第 1 步输出 → 插入技术要求 → `intermediate/02_technical_requirements.docx`
3. 第 2 步输出 → 插入架构 Markdown 和 PNG
4. WPS 更新目录、重新分页
5. 压缩目录区域段前段后和行距
6. 结构审计和 WPS 逐页渲染

最终结构审计结果：

- 引用标准：1 张表，39 行、4 列。
- 技术要求：35 个 Markdown 内容块，6 张表，15 个二/三级标题。
- 其中三级标题 8 个。
- 架构设计：10 个段落，1 张图片，1 个 `标题_图` 图题。
- 三个目标内容控件全部保留。
- 没有残留“单击此处输入文字”。

最终页面检查结果：

- A4 纵向，共 16 页。
- 引用标准表跨页正常，续页表头正常。
- 技术要求表格无裁切、重叠和越界。
- 架构图、图题及后续正文排版正常。
- 目录为单页，包含第 1～4 章。

测试报告：

```text
process/ais_bid_solution_test/qa/validation_report.md
```

最终视觉验收基准：

```text
process/ais_bid_solution_test/qa/final_render_v4.pdf
process/ais_bid_solution_test/qa/pages_v4/
```

`final_render.pdf`、`v2`、`v3` 和对应页面目录是修正过程中的旧版本；
`v4` 才是最终视觉基准。

## 9. 测试中发现并修复的问题

### 9.1 三级标题误用图题编号

旧 requirements 实现硬编码 `abstractNumId=4` 作为三级标题模板。
在投标技术方案模板里，ID 4 实际是图题编号，导致：

```text
图 1. 样机一（AIS 主板）
图 1. 样机二（带机箱整机）
```

现已修改为：根据模板 `Heading 3` 的 style ID，动态寻找与之关联的
三级标题编号定义。

修复位置：

```text
tools/word_template_inserter/profiles/requirements.py
```

修复后正确显示：

```text
3.4.1 样机一（AIS 主板）
3.4.2 样机二（带机箱整机）
3.7.1 可靠性要求
...
```

不要退回固定编号 ID。

### 9.2 目录没有自动更新

插入标题后模板目录仍只显示第 1 章。当前使用 WPS COM 更新：

```powershell
$toc = $document.TablesOfContents.Item(1)
$toc.Update()
$document.Repaginate()
$document.Save()
```

建议后续把“更新目录”封装成正式工具步骤。

### 9.3 更新目录后多出一页

目录段落继承了较大的正文行距，最后一个目录项单独占据第二页。
当前处理是仅压缩目录区域：

```powershell
$toc.Range.ParagraphFormat.SpaceBefore = 0
$toc.Range.ParagraphFormat.SpaceAfter = 0
$toc.Range.ParagraphFormat.LineSpacingRule = 0
```

正文样式没有改动。建议把这部分和目录更新一起封装。

## 10. 当前最终文件及工作区警告

用户已将上一轮生成并逐页验收的最终文件重命名为：

```text
output/4.RSC1.AIS.FB_AIS船舶自动识别系统_投标技术方案.docx
```

这就是当前正式的最终测试文件，不是文件丢失。

交接前已再次完成结构核对：

- `reference_standards`：1 个控件，内含 1 张引用标准表。
- `technical_requirements`：1 个控件，内含 6 张技术要求表格。
- `architecture_composition`：1 个控件，内含 1 张架构图。
- 更新后的目录内容仍然存在。

以下文件仍可作为恢复和问题定位用中间件：

```text
process/ais_bid_solution_test/intermediate/03_before_toc_update.docx
process/ais_bid_solution_test/intermediate/04_before_toc_compact.docx
```

当前 `output` 中还存在一个名称异常的文件：

```text
RSC1.AIS.FB_AIS船舶自动识别系统_投标技术方案_test_.docx
```

不要在未审计前将它当作最终成果；正式文件是本节开头列出的
`4.RSC1.AIS.FB_AIS船舶自动识别系统_投标技术方案.docx`。

另外，Git 工作区目前很脏，含用户原有修改和大量未跟踪文件。
不要执行 `git reset --hard`、`git checkout --`，不要清理或覆盖无关文件。

## 11. 渲染环境

工作区依赖：

```text
Python:
C:\Users\Zz\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe

Documents skill:
C:\Users\Zz\.codex\plugins\cache\openai-primary-runtime\documents\26.727.11326\skills\documents
```

本机当前没有可用的 LibreOffice/soffice，
`render_docx.py` 会以 `WinError 2` 失败。

可用替代流程：

```powershell
cscript.exe //nologo //E:JScript `
  "scripts\wps_export_pdf.js" `
  "输入.docx" `
  "输出.pdf"
```

然后使用 Poppler：

```text
C:\Users\Zz\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\poppler\Library\bin\pdftoppm.exe
```

将 PDF 转成 PNG，逐页检查。

## 12. 当前限制

1. `requirements` 配置档仍依赖 documents skill 的
   `scripts/table_geometry.py`，因此需要 `--skill-root`。
2. 目录更新与目录压缩尚未集成进统一 CLI。
3. 引用标准表仍通过独立 WPS JScript 插入，尚未纳入
   `word_template_inserter` 的 profile/fragment 体系。
4. generic 配置档暂不处理复杂嵌套列表、公式、交叉引用和书签。
5. 表题协议已经定义，但本轮架构测试没有验证 Markdown 表题插入。
6. WPS 保存可能改变部分 OOXML 包结构，因此每次最终保存后必须重新做
   内容控件结构审计和逐页渲染。

## 13. 建议下一步

按优先级建议：

1. 将引用标准、requirements、generic、目录更新封装成一个正式流水线命令，
   由 manifest 配置每个 Tag 的数据源和 profile。
2. 为流水线增加运行清单，例如：

   ```yaml
   template: ...
   output: ...
   sections:
     - tag: reference_standards
       type: word_fragment
       source: config/reference_standards.docx
     - tag: technical_requirements
       profile: requirements
       source: config/technical_requirements.md
     - tag: architecture_composition
       profile: generic
       source: process/.../architecture_composition.md
   update_toc: true
   ```

3. 将 `table_geometry.py` 的必要能力内置到工具，去掉易变化的 skill 路径依赖。
4. 为每个 profile 添加自动化回归测试，至少覆盖：
   - 重复填充不残留旧图片；
   - 标题编号不依赖固定 abstractNum ID；
   - 跨页表格重复表头；
   - 内容控件始终保留；
   - 目录更新后页码一致。
5. 设计生产级过程目录命名规则，例如：

   ```text
   process/<项目代号>/<文档类型>/<run-id>/
   ```

## 14. 操作约束

- 全局指令禁止批量或递归删除。
- 不要使用 `Remove-Item -Recurse`、`rm -rf`、`rd /s` 等。
- 删除文件时一次只能删除一个明确路径。
- 所有源模板默认不覆盖，输出使用新文件名。
- 修改 DOCX 后必须进行结构审计和页面渲染。
- Mermaid 技术图必须保留 JSON、`.mmd`、PNG、draw.io，不要只留 PNG。
- 用户文件和当前脏工作区中的无关改动必须保留。

## 15. 最重要的入口文件

新 Agent 建议按此顺序阅读：

1. `handoff.md`（本文件）
2. `tools/word_template_inserter/README.md`
3. `tools/word_template_inserter/cli.py`
4. `tools/word_template_inserter/profiles/generic.py`
5. `tools/word_template_inserter/profiles/requirements.py`
6. `scripts/insert_reference_standards.js`
7. `scripts/wps_export_pdf.js`
8. `process/ais_bid_solution_test/README.md`
9. `process/ais_bid_solution_test/qa/validation_report.md`

## 16. 2026-07-29 标题自动编号修复（待用户实测确认）

本次已在项目通用工具 `tools/word_template_inserter/` 中确定标题编号处理规则，
不得在后续修改中退回 AIS、固定章节号、固定 Tag、固定样式 ID、
`abstractNumId` 或 `numId` 的业务特例。

已确定的通用行为：

1. 目标内容控件内已有可唯一解析的 Heading 分层编号实例时，
   新标题复用对应层级的模板编号实例。
2. 空内容控件或不存在可复用实例时，仅使用模板原有 Heading 样式，
   不创建局部编号，也不写入无必要的段落级 `numPr`。
3. 仅当父标题的编号已经物化为可见文字且自动编号关闭时，
   才创建局部多级编号兼容定义。
4. 局部定义的 `abstractNumId`、`numId`、`nsid` 和 `tmpl`
   均根据当前 OOXML 包动态分配；`nsid/tmpl` 按不区分大小写的联合集合查重。
5. 局部定义移除所有 `w:pStyle`，避免 WPS 将模板原始 Heading 样式
   反向绑定到局部编号；标题仍使用模板原有 Heading 样式。
6. 同一作用域重复填充复用既有定义，不累积 `abstractNum` 或 `num`；
   层级跳跃、父编号层级不匹配或模板编号层级缺失时明确失败。
7. `generic`、`requirements` 的公共入口和 Markdown 标题映射保持不变。

已完成的自动化与文档回归：

- 编号及插入器测试共 27 项通过。
- AIS 最终版受控模板 SHA-256 保持
  `2B4FC4F68F44C37E1D6B7800ED26833E1F815C1746731EC4F37DCA50D0E7685A`，
  未被覆盖。
- 验证输出为
  `output/4.RSC1.AIS.FB_AIS船舶自动识别系统_投标技术方案_标题编号修复验证版.docx`。
- WPS 只读渲染确认数据库设计标题为 `4.6.1`～`4.6.4`，
  其四级标题为 `4.6.2.1`～`4.6.2.5`。
- 通用“父标题编号物化”夹具确认 Heading 3～5 可按任意合法父编号连续编号。
- 重复填充结果与首次填充结果二进制一致；追踪库校验通过，
  正文未变化，因此未提交新的追踪增量。

当前状态：代码、测试、工具说明和验证文档均已就绪，等待用户在实际模板与
WPS/Word 环境中进一步测试。若实测发现差异，应优先保存问题文档副本并审计
`word/numbering.xml`、`word/styles.xml`、目标内容控件内标题段落的 `w:numPr`
及其渲染结果，不得先用业务专用样式或手写章节号绕过问题。
