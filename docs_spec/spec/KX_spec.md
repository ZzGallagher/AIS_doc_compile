---
spec_id: KX
spec_version: "1.0"
document_type: feasibility_analysis_report
document_type_name: 可行性分析报告
language: zh-CN
template_contract: KX_template_v1
reference_template: output/3.RSC1.AIS.KX_AIS船舶自动识别系统_可行性分析报告.docx
tag_case_sensitive: true
tag_naming: lower_snake_case
renderer_input_model: KXContentModel
controls:
  fields:
    - {tag: doc_no, alias: 文档编号, control_type: plain_text, level: inline, occurrences: 2, producer: project_data}
    - {tag: stage, alias: 项目阶段, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: software_no, alias: 软盘编号, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: security_level, alias: 密级, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: version, alias: 文档版本, control_type: plain_text, level: inline, occurrences: 2, producer: project_data}
    - {tag: project_name, alias: 项目名称, control_type: plain_text, level: inline, occurrences: 4, producer: project_data}
    - {tag: doc_name, alias: 文档名称, control_type: plain_text, level: inline, occurrences: 2, producer: project_data}
    - {tag: company_name, alias: 单位名称, control_type: plain_text, level: inline, occurrences: 2, producer: project_data}
    - {tag: drafter_name, alias: 编写人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: draft_date, alias: 编写日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: checker_name, alias: 校对人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: check_date, alias: 校对日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: reviewer_name, alias: 审核人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: review_date, alias: 审核日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: cosigner_name, alias: 会签人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: cosign_date, alias: 会签日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: std_reviewer_name, alias: 标审人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: std_review_date, alias: 标审日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: approver_name, alias: 批准人, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: approve_date, alias: 批准日期, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: identify_no, alias: 项目标识号, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: approved_no, alias: 已批准的标识号, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
    - {tag: product_code, alias: 产品代号, control_type: plain_text, level: inline, occurrences: 1, producer: project_data}
  generated_text:
    - {tag: project_overview, alias: 项目概述, control_type: plain_text, level: inline, occurrences: 1, producer: llm, output: single_paragraph}
    - {tag: project_objectives, alias: 项目目标, control_type: plain_text, level: inline, occurrences: 1, producer: llm, output: single_paragraph}
    - {tag: project_content, alias: 建设内容, control_type: plain_text, level: inline, occurrences: 1, producer: llm, output: single_paragraph}
  regions:
    - tag: reference_standards
      alias: 引用标准
      control_type: rich_text
      level: block
      occurrences: 1
      producer: deterministic
      allowed_blocks: [word_fragment]
    - tag: technical_requirements
      alias: 需求分析
      control_type: rich_text
      level: block
      occurrences: 1
      producer: deterministic
      allowed_blocks: [heading, paragraph, ordered_list, unordered_list, table]
    - tag: market_feasibility
      alias: 市场可行性
      control_type: rich_text
      level: block
      occurrences: 1
      producer: llm
      allowed_blocks: [paragraph]
    - tag: business_feasibility
      alias: 业务可行性
      control_type: rich_text
      level: block
      occurrences: 1
      producer: llm
      allowed_blocks: [paragraph]
    - tag: technical_feasibility
      alias: 技术可行性
      control_type: rich_text
      level: block
      occurrences: 1
      producer: llm
      allowed_blocks: [paragraph]
    - tag: project_schedule
      alias: 项目进度计划
      control_type: rich_text
      level: block
      occurrences: 1
      producer: deterministic
      allowed_blocks: [paragraph]
    - tag: risks_responses_kx
      alias: 风险及应对KX
      control_type: rich_text
      level: block
      occurrences: 1
      producer: llm
      allowed_blocks: [paragraph]
ignored_controls:
  - selector: untagged_content_control
    role: word_toc
    owner: word
---

# KX 可行性分析报告模板规范

## 1. 规范目的

本规范描述“可行性分析报告”Word 模板的用途、章节结构、内容控件接口、内容生成边界和渲染要求。它同时面向：

- 后续 Agent：明确应当生成什么、依据什么生成，以及哪些内容不得改写；
- 编排程序：决定每个 Tag 的生产者、输入来源和校验规则；
- Word Renderer：把结构化内容确定性地写入模板，并保持模板格式；
- 模板维护人员：识别模板静态区、动态区和人工复核点。

本规范不是可行性分析报告正文，也不是提示词集合。它是模板与生成系统之间的接口合同。

## 2. 方案评审与核心原则

推荐的数据流如下：

```text
项目资料 / 技术要求 / 标准 / 进度数据
                    ↓
            KX_spec 选择生产方式
                    ↓
       确定性解析器或章节级 LLM
                    ↓
         经校验的 KXContentModel
                    ↓
              固定 Word Renderer
                    ↓
       Word 模板 + Content Control Tag
                    ↓
                最终 DOCX
```

该路线比“把整个 Word 交给 Agent”更稳定。必须遵守以下原则：

1. **Tag 只负责定位。** 是否调用 LLM、需要哪些输入、允许哪些 Block，由本规范决定。
2. **Agent 负责内容，模板负责格式。** Agent 不得决定字体、字号、缩进、边框、页边距、分页和 Word 编号。
3. **确定性内容不经过 LLM。** 技术要求、引用标准、批准后的项目进度必须原文或确定性转换。
4. **先校验，后渲染。** 未通过字段、Tag、Schema 和来源校验的内容不得写入正式文档。
5. **最终 DOCX 是快照。** 数据、组件或提示规则变更后，应重新生成受影响文档，不依赖外部动态链接。

## 3. 文档作用

可行性分析报告用于说明某项目：

- 建设背景、目标、内容和依据；
- 已确认的设备、软件、接口、性能和环境等需求；
- 市场、业务、技术、资源和进度方面的可行性；
- 主要实施风险及对应措施；
- 项目是否具备继续实施和按期交付的条件。

报告的主要读者为项目负责人、技术负责人、质量人员、评审人员和批准人员。内容应当基于项目事实和受控资料，不得把推测写成已确认事实。

## 4. 模板章节结构

以下结构以 `KX_template_v1` 当前 Word 模板为准。标题文字和标题级别由模板维护；除第 3 章内部标题外，Renderer 不得重复插入章节标题。

```text
1 项目概况                                      Heading 1
  1.1 标识                                     Heading 2
  1.2 项目背景                                 Heading 2
  1.3 建设依据                                 Heading 2

2 建设目标和内容                                Heading 1
  2.1 建设目标                                 Heading 2
  2.2 建设内容                                 Heading 2

3 需求分析                                      Heading 1
  3.1—3.7 由 technical_requirements 生成        Heading 2
  其下细分标题                                  Heading 3

4 可行性分析                                    Heading 1
  4.1 市场分析                                 Heading 2
  4.2 业务分析                                 Heading 2
  4.3 技术可行性分析                           Heading 2
  4.4 资源可行性分析                           Heading 2
    软件资源分析                               Heading 3
      开发软件资源                             Heading 4
      测试软件资源                             Heading 4
      硬件资源可行性分析                       Heading 4
      可行性结论                               Heading 4
  4.5 进度可行性                               Heading 2

5 存在的风险及应对措施                          Heading 1

6 分析结论                                      Heading 1
```

目录只显示 Heading 1 和 Heading 2。Word 的多级列表负责生成可见编号；内容文本中不得手工拼接 `4.1`、`3.4.1` 等编号。

## 5. 内容所有权

### 5.1 项目数据直接填充

YAML Front Matter 中 `controls.fields` 列出的 Tag 均来自受控项目数据。值必须是字符串；尚未签署或尚未填写的人员、日期等字段可按当前业务规则使用 `/`，不得使用 `null`。

同一 Tag 可以在封面、摘要或正文中出现多次。Renderer 必须：

- 找出并填充全部同名控件；
- 保证全部实例使用同一值；
- 按 Front Matter 的 `occurrences` 校验当前模板；
- 不把 Word 内部控件 ID 当作稳定接口。

### 5.2 LLM 生成内容

只有以下 Tag 允许由 LLM 生成：

| Tag | 对应位置 | 控件形态 | 输出约束 |
|---|---|---|---|
| `project_overview` | 1.2 项目背景 | 行内纯文本 | 单段，不得包含换行、列表或表格 |
| `project_objectives` | 2.1 建设目标 | 行内纯文本 | 单段，不得包含换行、列表或表格 |
| `project_content` | 2.2 建设内容 | 行内纯文本 | 单段，不得包含换行、列表或表格 |
| `market_feasibility` | 4.1 市场分析 | 块级富文本 | 只允许正文段落，不插入标题 |
| `business_feasibility` | 4.2 业务分析 | 块级富文本 | 只允许正文段落，不插入标题 |
| `technical_feasibility` | 4.3 技术可行性分析 | 块级富文本 | 只允许正文段落，不插入标题 |
| `risks_responses_kx` | 第 5 章风险正文 | 块级富文本 | 每项风险一个正文段落，不插入标题 |

LLM 只能生成上述 Tag。任何未知 Tag、确定性 Tag 或模板静态区内容都必须拒绝。

### 5.3 确定性区域

| Tag | 数据来源 | 处理方式 |
|---|---|---|
| `reference_standards` | 受控 Word 组件或确定性标准清单 | 原样插入 Word Fragment，禁止 LLM 改写 |
| `technical_requirements` | 技术要求 Markdown 第 3 章 | Markdown 解析为 Blocks 后渲染，禁止 LLM 改写 |
| `project_schedule` | 批准的里程碑/进度数据 | 确定性生成多个正文段落，禁止 LLM 修改日期和任务 |

### 5.4 模板静态区域

当前模板中，下列内容没有 Tag，程序不得修改：

- 内容摘要中的固定说明；
- 第 1.3 节引用标准前的引导文字；
- 第 4.4 节资源可行性分析及其软件清单表；
- 第 4.5 节项目进度前后的说明文字；
- 第 5 章风险管理通用说明；
- 第 6 章分析结论；
- 全部既有章节标题、页眉、页脚、封面布局和目录控件。

**复用警告：** 当前资源可行性和分析结论包含 AIS 项目相关事实，但没有内容控件。将本模板用于其他项目时，模板维护人员必须在生成前人工确认这些静态内容。Renderer 不得擅自修改它们，也不得假定它们对新项目仍然成立。

## 6. KXContentModel 接口

### 6.1 顶层结构

编排程序提交给 Renderer 的数据必须符合以下结构：

```json
{
  "document_type": "KX",
  "spec_version": "1.0",
  "template_contract": "KX_template_v1",
  "project_id": "RSC1.AIS",
  "fields": {
    "doc_no": "RSC1.AIS.KX",
    "stage": "S",
    "software_no": "/",
    "security_level": "公开",
    "version": "V1.00",
    "project_name": "AIS船舶自动识别系统",
    "doc_name": "可行性分析报告",
    "company_name": "北京瑞晟成科技发展有限公司",
    "drafter_name": "/",
    "draft_date": "/",
    "checker_name": "/",
    "check_date": "/",
    "reviewer_name": "/",
    "review_date": "/",
    "cosigner_name": "/",
    "cosign_date": "/",
    "std_reviewer_name": "/",
    "std_review_date": "/",
    "approver_name": "/",
    "approve_date": "/",
    "identify_no": "RSC1.AIS",
    "approved_no": "RSC1.DZHT.KX",
    "product_code": "R/P455"
  },
  "generated_text": {
    "project_overview": {
      "text": "……",
      "source_refs": ["PROJECT-BRIEF-001", "REQ-OVERVIEW"],
      "tbd": [],
      "warnings": []
    },
    "project_objectives": {
      "text": "……",
      "source_refs": ["CONTRACT-SCOPE", "REQ-CAPABILITY"],
      "tbd": [],
      "warnings": []
    },
    "project_content": {
      "text": "……",
      "source_refs": ["DELIVERABLE-LIST", "REQ-COMPOSITION"],
      "tbd": [],
      "warnings": []
    }
  },
  "sections": [
    {
      "section_id": "KX-3",
      "tag": "technical_requirements",
      "source_refs": ["TECH-REQ-MD#3"],
      "blocks": [
        {
          "type": "heading",
          "level": 2,
          "text": "设备用途与组成",
          "source_number": "3.1"
        }
      ],
      "tbd": [],
      "warnings": []
    },
    {
      "section_id": "KX-4.1",
      "tag": "market_feasibility",
      "source_refs": ["PROJECT-BRIEF-001"],
      "blocks": [
        {
          "type": "paragraph",
          "text": "……"
        }
      ],
      "tbd": [],
      "warnings": []
    }
  ]
}
```

`document_type`、`spec_version` 和 `template_contract` 必须与本规范完全一致。Renderer 不接受兼容猜测。

编排完成后的 `sections` 必须恰好包含 Front Matter 中登记的全部七个 Region Tag，每个 Tag 一次。LLM 只负责其中四个 `producer: llm` 区域，其他三个区域由确定性程序补齐。`generated_text` 必须恰好包含三个已登记键。数组顺序不作为定位依据，Renderer 始终按 Tag 定位，但建议按模板章节顺序输出以便审阅。

### 6.2 Block 类型

#### heading

```json
{
  "type": "heading",
  "level": 2,
  "text": "设备用途与组成",
  "source_number": "3.1"
}
```

- `level` 在当前模板中只允许 `2` 或 `3`；
- `text` 不得包含可见章节编号；
- `source_number` 仅用于顺序和追溯校验，不作为普通文本写入 Word。

#### paragraph

```json
{
  "type": "paragraph",
  "text": "设备采用直流供电……"
}
```

#### ordered_list / unordered_list

```json
{
  "type": "ordered_list",
  "items": [
    "第一项要求",
    "第二项要求"
  ]
}
```

列表必须渲染为真实 Word 编号或项目符号列表，不得把序号或符号拼入正文字符串。

#### table

```json
{
  "type": "table",
  "columns": [
    {"key": "item", "title": "项目"},
    {"key": "requirement", "title": "要求"}
  ],
  "rows": [
    {"item": "供电", "requirement": "DC 27 V"}
  ]
}
```

所有行必须具有相同列集合。LLM 生成区域当前不允许表格；表格仅用于确定性的 `technical_requirements`。

#### word_fragment

```json
{
  "type": "word_fragment",
  "component_id": "reference_standards"
}
```

`word_fragment` 只能由编排程序生成。LLM 不得指定文件路径、组件 ID 或关系 ID。

### 6.3 禁止字段

LLM 输出和 Content Model 均不得携带以下排版属性：

- 字体、字号、颜色；
- 缩进、行距、段前段后；
- 页边距、分页符、分节符；
- Word 样式 ID、编号 ID、关系 ID；
- 表格线型、固定行高、绝对列宽；
- 页眉、页脚、目录和域代码。

Renderer 发现这些字段时必须拒绝该结果，而不是静默忽略。

## 7. LLM 章节写作合同

### 7.1 通用输入

每次生成只能提供与目标 Tag 相关的资料，至少包括：

- 项目基本信息和合同/任务范围；
- 技术要求中与本章节相关的条目；
- 项目组成、交付物和验证安排；
- 已批准的进度、接口、资源或风险事实；
- 可追溯的来源 ID。

来源优先级为：受控原文或批准数据 > 项目事实库 > 基于事实的 LLM 归纳。来源不足时必须填写 `tbd` 和 `warnings`，不得猜测。

### 7.2 各区域要求

#### `project_overview`

- 目的：说明应用背景、现实需求、项目对象和建设必要性；
- 必须依据：项目概述、应用场景、核心需求；
- 输出：一个连续段落；
- 禁止：虚构政策、客户、市场规模和未经提供的系统能力。

#### `project_objectives`

- 目的：说明项目最终应形成的能力和成果；
- 必须覆盖：目标能力、交付结果、主要约束和验证目标；
- 输出：一个连续段落；
- 禁止：把建设过程写成目标，或新增合同外的承诺。

#### `project_content`

- 目的：说明项目实施和交付范围；
- 必须覆盖：硬件、软件、集成、测试、资料和交付物中适用的部分；
- 输出：一个连续段落；
- 禁止：编造未提供的设备数量、接口和试验。

#### `market_feasibility`

- 目的：论证目标产品的应用场景和需求合理性；
- 必须覆盖：目标用户/场景、实际用途、需求持续性或集成价值；
- 可输出一至三个正文段落；
- 没有可靠来源时不得给出市场容量、份额、价格、增长率或竞争排名。

#### `business_feasibility`

- 目的：论证业务范围、交付关系和实施流程可执行；
- 必须覆盖：建设边界、交付物、协同关系、验证或验收可操作性；
- 可输出一至三个正文段落；
- 不得把尚未确认的组织、人员和职责写成事实。

#### `technical_feasibility`

- 目的：论证关键技术能够设计、实现、集成和验证；
- 必须覆盖：技术成熟度、关键数据/功能链路、接口、实现基础和验证条件；
- 可输出一至三个正文段落；
- 不得新增技术要求中没有依据的接口、算法、频率、精度或环境指标。

#### `risks_responses_kx`

- 目的：识别与本项目直接相关的风险并给出可执行措施；
- 每个风险单独一个正文段落；
- 每段按“风险名称和事实背景 → 原因/影响 → 应对措施”组织；
- 必须考虑技术风险、管理风险、进度风险；
- 技术风险中至少考虑技术实现、接口/联调和验证/试验，不适用的类别不得硬写；
- 风险数量由事实决定，不为凑数量编造风险。

### 7.3 LLM 输出校验

每个生成结果必须：

- Tag 位于允许的 LLM Tag 白名单；
- 至少包含一个有效 `source_refs`；
- 不包含标题编号和模板已有标题；
- 不包含确定性来源中的新增数字或改写数字；
- 不包含“根据经验”“通常认为”等无法追溯的确定性结论；
- 在信息不足时使用 `TBD` 并给出具体 warning。

## 8. 确定性转换规则

### 8.1 `technical_requirements`

1. 在技术要求 Markdown 中定位一级标题 `# 3. 技术要求`；
2. 读取其后内容，直到下一个一级标题或文件结束；
3. 不插入根标题，因为模板已经包含 `3 需求分析`；
4. `##` 转为 Heading 2，`###` 转为 Heading 3；
5. 从显示文本中移除 `3.1`、`3.4.1` 等编号，将原编号保存在 `source_number`；
6. 普通段落、有序列表、无序列表和 Markdown 表格分别转为相应 Block；
7. 所有文字、数字、单位、标点和表格单元格必须与 Markdown 原文一致；
8. Word 编号由模板多级列表产生，不写成普通文字；
9. 表格单元格段落使用 `表格文字`，表头保留统一底色、加粗和重复表头属性。

### 8.2 `reference_standards`

- 来源是受控 Word Fragment 或等价的确定性标准清单；
- 优先深复制完整段落和表格 XML；
- 必须保留列宽、边框、表头、跨页设置和文本样式；
- 如果组件含图片、超链接、脚注或其他关系部件，必须同步复制 Relationships 和资源文件；
- 不得通过 LLM 重写标准名称、编号和版本。

### 8.3 `project_schedule`

- 日期、里程碑和活动来自批准的数据源；
- 每个里程碑渲染为独立 `Normal` 段落；
- 保持原日期、顺序、任务和标点；
- LLM 可以分析进度风险，但不得修改 `project_schedule` 的事实。

## 9. Word Renderer 合同

### 9.1 控件定位与替换

- 使用 `w:sdtPr/w:tag/@w:val` 精确匹配，区分大小写；
- Field Control 可以按注册表出现多次，必须全部填充；
- Region Control 必须恰好出现一次；
- Alias 和内部 ID 仅用于错误信息；
- 忽略无 Tag 的目录控件；
- 保留 `<w:sdt>` 和 `<w:sdtPr>`，只清空并重建 `<w:sdtContent>`；
- 写入真实内容后移除 `w:showingPlcHdr`；
- 不删除控件，因此再次运行时应覆盖而不是追加。

### 9.2 样式映射

| 内容 | Word 样式/处理 |
|---|---|
| 普通正文 | `Normal` |
| 技术要求二级标题 | `Heading 2` |
| 技术要求三级标题 | `Heading 3` |
| 表格单元格文字 | `表格文字` |
| 列表 | 真实 Word Numbering |
| 引用标准 | 保留 Word Fragment 自身样式 |

Renderer 不得大量写入直接字体和段落格式。若模板样式不存在，应当终止并报告，而不是创建一个外观近似的新样式。

### 9.3 目录

所有区域写入完成后，只更新 Word 目录本身。不得执行不受控的全篇域更新或强制重新分页。更新后必须检查：

- 目录中没有“错误！未定义书签”；
- 1—6 章和 3.1—3.7 页码正确；
- 目录不显示 Heading 3/4；
- 正文标题编号连续。

## 10. 校验和错误处理

### 10.1 生成前

- 校验 `spec_version` 和 `template_contract`；
- 校验全部必需 Tag、控件类型、层级和出现次数；
- 校验 Field Control 与 Region Control 没有互换；
- 校验 `fields` 全部为字符串；
- 校验三个 `generated_text` 均为单段纯文本；
- 校验确定性输入文件存在且可读取。

### 10.2 生成中

- 未知 Tag：失败；
- 缺少或重复 Region Control：失败；
- Field Control 出现次数与注册表不同：失败；
- 不允许的 Block：失败；
- 非矩形表格：失败；
- LLM 输出排版字段：失败；
- 确定性文本缺项或被改写：失败；
- 缺少来源的事实：进入 `tbd`/`warnings`，不得静默补写。

### 10.3 生成后

- 重新打开 DOCX，确认压缩包和 OOXML 可读取；
- 核对所有目标控件仍存在；
- 核对控件中占位文字已清除；
- 核对字段重复实例值一致；
- 核对技术要求文字、标题、列表和表格完整；
- 核对引用标准和进度与来源一致；
- 核对标题样式、编号、目录、跨页表头和表格文字样式；
- 连续生成两次，第二次结果不得重复追加内容；
- 在 Microsoft Word 和目标使用环境 WPS 中逐页检查，无截断、溢出、错误书签或异常分页。

## 11. 其他项目复用流程

1. 复制经过确认的 `KX_template_v1` 模板，不要从已生成的交付文档反向充当模板；
2. 准备项目字段、技术要求、引用标准、批准进度和其他事实资料；
3. 按本规范逐 Tag 选择直接数据、确定性转换或 LLM；
4. 对 LLM 结果进行 Schema、来源和内容边界校验；
5. 编译为完整 `KXContentModel`；
6. Renderer 填充全部控件并保留控件；
7. 只更新目录，执行结构校验和逐页版式检查；
8. 人工复核未控件化的资源可行性、分析结论和其他静态文字；
9. 输出新的 DOCX 快照，并记录所用模板版本、规范版本和输入资料版本。

## 12. 当前版本限制

- 本规范只描述当前模板，不新增内容控件；
- 第 4.4 节和第 6 章不是完全自动化区域；
- 三个长文本字段是行内纯文本控件，只能承载单段文字；
- 当前 LLM 块级区域只允许正文段落；
- 技术要求区域只定义到 Heading 3；
- Word Fragment 第一阶段应优先限制为文字和普通表格；
- 模板结构或 Tag 发生任何变化时，必须提升 `template_contract` 或 `spec_version`，并同步更新本文件。
