# Word 自动化文档生成系统------会话交接文档

## 1. 我们正在做什么

目标是搭建一套**面向工程/质量体系文件的自动化 Word 文档生成系统**。

当前典型场景：

- 项目技术要求已经整理为 Markdown；
- 一个项目需要生成多份 Word 文件，例如需求分析、设计说明书、测试大纲、质量计划等；
- 多个文件之间存在大量公共内容复用，例如：
  - 技术要求；
  - 引用标准表；
  - 项目进度；
  - 项目组成；
  - 项目成员；
  - 固定审批内容；
- 需要尽量保持现有 Word 模板中的：
  - 标题样式；
  - 正文样式；
  - 表格格式；
  - 页眉页脚；
  - 多级编号；
  - 版式布局；
- AI 负责生成或组织"内容"，Word 模板与 Renderer 负责"格式和渲染"。

当前项目不应被理解成"让 AI 直接写 Word"，而应理解成：

> **项目知识 / 技术要求 → 结构化文档内容 → Word Renderer → Word 模板 → 最终 DOCX**

------------------------------------------------------------------------

# 2. 已经确定的总体架构

目前确定采用分层方案：

``` text
Source Layer
原始技术要求 Markdown
标准
合同
项目资料
        ↓
Knowledge Layer
Requirements / Facts / Project Data
        ↓
Document Specification
Document Spec / Section Spec
        ↓
Agent
        ↓
Document Content Model
Section / Block
        ↓
Word Renderer
        ↓
Word Template + Content Control
        ↓
最终 DOCX
```

核心原则：

> Agent 负责"写什么"，模板和 Renderer 负责"长什么样"。

不要让 Agent 自己决定 Word 中字体、字号、缩进、表格线、页边距等排版细节。

------------------------------------------------------------------------

# 3. 已确定的数据模型思路

## 3.1 Document Content Model

一份完整文档应表示成结构化数据，而不是只保存一个 Markdown 大字符串。

建议结构：

``` json
{
  "document_id": "SDD",
  "document_type": "software_design_description",
  "title": "软件设计说明书",

  "metadata": {
    "project_name": "XXX系统",
    "project_code": "PRJ-001",
    "document_no": "SDD-001",
    "version": "V1.0",
    "author": "张三"
  },

  "sections": []
}
```

------------------------------------------------------------------------

## 3.2 Section Schema

章节是生成和渲染的核心单位。

建议至少包含：

``` json
{
  "section_id": "SDD-4.1",
  "title": "电源设计",

  "target": {
    "type": "content_control",
    "tag": "SDD_POWER_DESIGN"
  },

  "source_refs": {
    "requirements": [
      "REQ-PWR-001",
      "REQ-PWR-002"
    ]
  },

  "blocks": []
}
```

其中：

- `section_id`：逻辑章节 ID；
- `target.tag`：Word 中内容控件 Tag；
- `source_refs`：该章节依赖哪些需求或事实；
- `blocks`：真正需要渲染的内容。

------------------------------------------------------------------------

## 3.3 Block Schema

第一版只做这些类型就够：

``` text
paragraph
list
table
image
component
source_fragment
```

例如：

``` json
{
  "type": "paragraph",
  "style": "body",
  "text": "设备采用27V直流供电……"
}
```

表格：

``` json
{
  "type": "table",
  "columns": [
    {"key": "item", "title": "项目"},
    {"key": "value", "title": "指标"}
  ],
  "rows": [
    {"item": "输入电压", "value": "27V DC"},
    {"item": "最大功耗", "value": "≤50W"}
  ]
}
```

Word Renderer 根据 Block 类型生成真正的 Word 段落、列表和表格。

------------------------------------------------------------------------

# 4. Agent 应如何写各类文件

不采用：

> "给 Agent 整个 Word 模板 + 全部技术要求，让它自己写完整文档。"

确定采用：

> **Document Spec + Section Spec + 相关技术要求/事实 → Agent 按章节生成。**

例如每种文档都应定义自己的编写规则：

``` yaml
document_id: SDD
name: 软件设计说明书

purpose:
  描述软件总体架构、模块设计、接口设计和关键处理逻辑。

writing_principles:
  - 以设计实现为核心
  - 所有关键设计应能追溯到需求
  - 不得虚构未提供的接口、算法、硬件参数
  - 缺失内容使用 TBD
```

然后章节级：

``` yaml
section_id: SDD-4.2
title: 通信接口设计

purpose:
  描述系统通信接口、通信方式、数据交互和异常处理设计。

required_topics:
  - 接口对象
  - 接口形式
  - 协议
  - 数据流向
  - 异常处理
```

Agent 最好输出结构化结果：

``` json
{
  "section_id": "SDD-4.2",
  "blocks": [...],
  "requirements_used": [
    "REQ-COM-001",
    "REQ-COM-002"
  ],
  "tbd": [],
  "warnings": []
}
```

------------------------------------------------------------------------

# 5. 技术要求 Markdown 的处理路线

当前已有文件：

``` text
AIS船舶自动识别系统技术要求.md
```

其中包含：

``` text
# 1. 项目概述
# 2. 引用文件
# 3. 技术要求
## 3.1 设备用途与组成
## 3.2 功能要求
...
### 3.4.1 样机一
...
```

需求分析类文档中，需要把：

``` text
# 3. 技术要求
```

下面全部内容**原文复制**进 Word 第 3 章。

这类任务绝对不经过 Agent。

确定路线：

``` text
Markdown
    ↓
Markdown Parser
    ↓
AST / Blocks
    ↓
Word Renderer
    ↓
Content Control
    ↓
Word
```

原因：

- 内容已经确定；
- 不允许 AI 改标点、措辞、数字；
- 只是从 Markdown 结构转换为 Word 结构。

------------------------------------------------------------------------

# 6. 技术要求 MD 应如何准备

MD 继续使用规范 Markdown：

``` markdown
# 3. 技术要求

## 3.1 设备用途与组成

正文……

| 样机 | 数量 | 组成与用途 |
|---|---:|---|
| 样机一 | 1 套 | …… |

## 3.2 功能要求

设备应具备以下功能：

1. 功能一
2. 功能二

## 3.4 接口要求

### 3.4.1 样机一

……
```

约定：

``` text
#      一级章节
##     二级章节
###    三级章节
####   四级章节

普通文字 = 正文

1. xxx = 有序列表
- xxx  = 无序列表

Markdown Table = Word Table
```

MD 中不要加入 Word 专属排版信息，例如：

- 字号；
- 宋体/黑体；
- 大量空格；
- Tab；
- HTML font 标签；
- 人工分页。

------------------------------------------------------------------------

# 7. Word 模板中"技术要求"的设置

假设目标 Word 已经有：

``` text
3 需求分析
```

则删除模板中预先写好的空白：

``` text
3.1
3.2
3.3
……
```

只保留：

``` text
3 需求分析

[内容控件]

4 XXXXX
```

在"3 需求分析"下面插入**富文本内容控件**。

Tag：

``` text
TECHNICAL_REQUIREMENTS
```

注意：

> 内容控件应作为整个区域的锚点，而不是每一段一个控件。

然后 Renderer：

- 忽略 Markdown 根标题 `# 3. 技术要求`；
- `## 3.1 ...` → Word 二级标题样式；
- `### 3.4.1 ...` → Word 三级标题样式；
- 普通段落 → Word 正文样式；
- 有序列表 → Word 编号列表；
- Markdown 表格 → 真正 Word 表格。

------------------------------------------------------------------------

# 8. Word 标题编号的关键原则

Word 已经设置好标题样式和多级编号。

程序插入：

``` text
设备用途与组成
```

并应用"标题2"。

不要把：

``` text
3.1 设备用途与组成
```

作为普通文本写进去。

理想效果：

``` text
Heading 1
→ 3 需求分析

Heading 2
→ 3.1 设备用途与组成

Heading 3
→ 3.4.1 样机一
```

编号由 Word 自己生成。

否则后续插入章节后：

- 编号不会自动重排；
- 目录和交叉引用容易失效。

------------------------------------------------------------------------

# 9. 内容控件的定位

内容控件已经确定作为 Word 的**渲染锚点**。

它的职责：

``` text
告诉程序“内容插在哪里”
```

它不负责：

``` text
保存项目知识
生成内容
管理技术要求
```

建议两类内容控件：

## Field Control

用于：

``` text
ProjectName
DocumentNo
Version
Author
Date
```

使用"纯文本内容控件"。

------------------------------------------------------------------------

## Region Control

用于：

``` text
TECHNICAL_REQUIREMENTS
SDD_POWER_DESIGN
PROJECT_SCHEDULE
REFERENCE_STANDARDS
```

使用"富文本内容控件"。

因为区域里面可能有：

- 多段文字；
- 表格；
- 图片；
- 列表；
- 多级标题。

------------------------------------------------------------------------

# 10. 静态 Word 组件路线

已经确定：对于"多个文件中完全一致、格式也必须一致"的内容，不让 Agent 重写，也不转成 JSON 后重新创建。

应当做成：

``` text
Word Fragment / Word Component
```

目录建议：

``` text
components/
├── reference_standards.docx
├── project_schedule.docx
├── approval_table.docx
└── fixed_declaration.docx
```

------------------------------------------------------------------------

# 11. 引用标准表的处理

已有一张约 35 行的复杂"引用标准表"，多文件重复使用。

已确定最优路线：

``` text
reference_standards.docx
        ↓
完整保存原 Word 表格
        ↓
Renderer
        ↓
目标模板 Tag=REFERENCE_STANDARDS
```

不要：

- 转 JSON 后重建；
- 让 AI 重新生成；
- 每个模板里各放一份表格。

模板只放：

``` text
Tag = REFERENCE_STANDARDS
```

实际表格只维护：

``` text
components/reference_standards.docx
```

------------------------------------------------------------------------

# 12. 项目进度多段落的处理

已经讨论过一段固定的项目进度：

``` text
本项目主要活动进度可行性如下……

2026年6月1日前，完成项目调研；

2026年8月25日前……
……
```

在多个文件中需要：

- 原文；
- 原格式；
- 多次复用。

确定同样采用 Word 组件：

``` text
components/project_schedule.docx
```

在目标 Word 位置放富文本内容控件：

``` text
Tag = PROJECT_SCHEDULE
```

Renderer 把整个组件中的多个 `<w:p>` 段落原样深拷贝进去。

------------------------------------------------------------------------

# 13. Word Fragment 的统一处理

引用标准表和项目进度虽然外观不同：

``` text
引用标准 = 表题 + 表格
项目进度 = 多个段落
```

但 Renderer 中都统一视为：

``` text
word_fragment
```

不要写两个独立函数：

``` python
insert_reference_table()
insert_project_schedule()
```

统一：

``` python
insert_word_fragment()
```

核心逻辑：

``` python
from copy import deepcopy
from docx import Document
from docx.oxml.ns import qn


def find_content_control(doc, tag_value):
    for sdt in doc.element.body.iter(qn("w:sdt")):
        props = sdt.find(qn("w:sdtPr"))
        if props is None:
            continue

        tag = props.find(qn("w:tag"))
        if tag is None:
            continue

        if tag.get(qn("w:val")) == tag_value:
            content = sdt.find(qn("w:sdtContent"))

            if content is None:
                raise ValueError(
                    f"内容控件 {tag_value} 缺少 sdtContent"
                )

            return content

    raise ValueError(
        f"找不到内容控件 Tag={tag_value}"
    )


def insert_word_fragment(
    target_doc,
    component_path,
    tag,
):
    component = Document(component_path)

    target = find_content_control(
        target_doc,
        tag,
    )

    for child in list(target):
        target.remove(child)

    for element in component.element.body:

        if element.tag == qn("w:sectPr"):
            continue

        target.append(
            deepcopy(element)
        )
```

------------------------------------------------------------------------

# 14. 组件注册表

推荐：

``` json
{
  "REFERENCE_STANDARDS": {
    "type": "word_fragment",
    "file": "components/reference_standards.docx"
  },

  "PROJECT_SCHEDULE": {
    "type": "word_fragment",
    "file": "components/project_schedule.docx"
  }
}
```

这样模板中的 Tag 和组件形成一一映射。

------------------------------------------------------------------------

# 15. Word 组件的维护原则

组件是 Source of Truth。

例如：

``` text
project_schedule.docx
```

修改后：

> 已经生成的 Word 不会自动变化。

这是正常且推荐的。

正确流程：

``` text
修改组件
    ↓
重新生成受影响文档
```

最终交付文件应当是稳定快照。

不推荐正式文件依赖外部 INCLUDETEXT 动态链接，因为：

- 路径可能失效；
- 文件移动后会出问题；
- 脱离生成环境后不稳定；
- 版本管理困难。

------------------------------------------------------------------------

# 16. 已讨论但不推荐作为主路线的方案

## 16.1 整个 Word 模板交给 Agent

不推荐：

``` text
技术要求 + Word模板
        ↓
Agent
        ↓
完整Word
```

问题：

- 同一指标在不同文件可能写得不同；
- 可追溯性差；
- 修改技术要求后难定位影响范围；
- Agent 容易漏内容；
- 格式不稳定；
- 复用内容被重复生成。

------------------------------------------------------------------------

## 16.2 大量 Markdown → Word 一次性转换

Markdown 仍可作为：

- 技术要求源文件；
- 调试查看格式；
- 人工审阅格式；

但不应成为整个系统唯一的数据源。

AI 生成的动态文档内容更推荐：

``` text
Structured Content / Blocks
```

而不是一个巨大的 Markdown 字符串。

------------------------------------------------------------------------

# 17. Word 模板布局路线

封面已经讨论过。

建议：

``` text
页面边框
+
无边框布局表格
+
少量嵌套业务表格
+
内容控件
```

原则：

> 表格负责布局，内容控件负责字段/区域定位。

例如封面：

``` text
1列布局表
├── 文档编号区域
├── 标题区域
├── 编审信息
└── 公司名称
```

动态字段放：

``` text
ProjectName
DocumentNo
Version
Author
Reviewer
```

------------------------------------------------------------------------

# 18. 表格嵌套结论

"外层无边框布局表 + 内部业务表"可以使用。

程序操作便利程度约：

``` text
8/10
```

建议最多两层：

``` text
Layout Table
    ↓
Business Table
```

绝对不要：

``` text
Table
  ↓
Table
  ↓
Table
  ↓
Table
```

否则 XML 和维护复杂度急剧上升。

------------------------------------------------------------------------

# 19. 当前 Word Renderer 推荐技术栈

第一阶段：

``` text
Python
python-docx
lxml / python-docx 底层 XML
markdown-it-py
```

用途：

- `python-docx`：读取/创建普通段落和表格；
- XML：处理内容控件 `<w:sdt>`、复制 Word fragment；
- `markdown-it-py`：把 Markdown 解析成 AST / Token。

------------------------------------------------------------------------

# 20. 当前建议的工程目录

``` text
document-generator/
│
├── knowledge/
│   ├── requirements.json
│   ├── project.json
│   ├── components.json
│   └── interfaces.json
│
├── specs/
│   ├── SDD.yaml
│   ├── TEST_PLAN.yaml
│   └── QUALITY_PLAN.yaml
│
├── generated/
│   ├── SDD.json
│   ├── TEST_PLAN.json
│   └── QUALITY_PLAN.json
│
├── templates/
│   ├── base_template.docx
│   ├── SDD.docx
│   ├── TEST_PLAN.docx
│   └── QUALITY_PLAN.docx
│
├── components/
│   ├── reference_standards.docx
│   ├── project_schedule.docx
│   └── approval_table.docx
│
├── config/
│   └── component_registry.json
│
├── assets/
│   └── ...
│
├── renderer/
│   ├── content_control.py
│   ├── markdown.py
│   ├── paragraph.py
│   ├── table.py
│   ├── image.py
│   └── component.py
│
└── output/
```

------------------------------------------------------------------------

# 21. 非常重要：格式控制原则

已有 Word 文档中的：

- 标题1；
- 标题2；
- 标题3；
- 正文；
- 表格；
- 编号列表；

样式都已经配置好。

所以 Python 不应大量写：

``` python
font.name = "宋体"
font.size = ...
paragraph_format.left_indent = ...
```

而应该：

``` python
paragraph.style = "某已有样式"
```

即：

> **Word 模板负责样式，Python Renderer 负责结构。**

否则几十份文件以后改字号，会非常痛苦。

------------------------------------------------------------------------

# 22. 绝对不能再踩的坑

## 坑 1：让 Agent 重新生成已经确定的原文

例如：

- 技术要求原文；
- 固定项目进度；
- 固定标准表；
- 合同条款。

绝对不要：

``` text
原文 → Agent → “请保持不变”
```

LLM 可能：

- 改措辞；
- 改标点；
- 合并段落；
- 改数字；
- 漏内容。

确定内容应走：

``` text
Parser / Word Fragment / Direct Value
```

------------------------------------------------------------------------

## 坑 2：让 Agent 负责 Word 排版

不要让 Agent 决定：

- 字号；
- 字体；
- 行距；
- 缩进；
- 边框；
- 页边距；
- 标题编号。

这些全部交给：

``` text
Word Template + Renderer
```

------------------------------------------------------------------------

## 坑 3：把所有内容都转成一个"大 Markdown"

Markdown 可以用，但如果里面包含：

- 表格；
- 图片；
- 列表；
- 标题；
- 正文；

最终仍然需要解析。

动态内容更推荐：

``` text
Document → Section → Block
```

------------------------------------------------------------------------

## 坑 4：用标题文字作为长期定位依据

不要写：

``` python
find("3.2 功能要求")
```

因为以后标题可能改名。

长期定位应使用：

``` text
Section ID
Content Control Tag
Requirement ID
```

------------------------------------------------------------------------

## 坑 5：给每个段落设置一个内容控件

不要：

``` text
SDD_POWER_P1
SDD_POWER_P2
SDD_POWER_TABLE1
SDD_POWER_P3
```

内容控件应该是**区域锚点**：

``` text
SDD_POWER_DESIGN
```

区域内部由 Renderer 动态生成多个 Block。

------------------------------------------------------------------------

## 坑 6：把复杂固定 Word 表格转 JSON 后重建

像 35 行"引用标准表"已经排好版且内容固定。

不要：

``` text
Word表格
  ↓
JSON
  ↓
Python重建Word表格
```

这样会重新处理：

- 列宽；
- 边框；
- 行高；
- 表头；
- 单元格边距；
- 跨页；
- 字体。

应直接：

``` text
Word Fragment → 深拷贝 XML
```

------------------------------------------------------------------------

## 坑 7：大量使用文本框和浮动 Shape

模板应尽量避免：

- 浮动文本框；
- Shape 中的文字；
- 大量空格；
- `……`；
- `_____`；
- 用回车强行定位。

优先：

``` text
表格
页面边框
段落样式
内容控件
```

------------------------------------------------------------------------

## 坑 8：内容控件类型选错

小字段：

``` text
ProjectName
Author
Version
```

→ 纯文本内容控件。

复杂区域：

``` text
技术要求
项目进度
引用标准
设计章节
```

→ 富文本内容控件。

------------------------------------------------------------------------

## 坑 9：内容控件只包住一个 run，而不是块级区域

程序要插入：

``` text
Paragraph
Table
Paragraph
```

时，需要块级富文本控件。

建议在 Word 中：

> 选中完整空白段落，包括 `¶`，再创建富文本内容控件。

否则容易形成行内 `<w:sdt>`，后续插表格很麻烦。

------------------------------------------------------------------------

## 坑 10：组件中包含图片后仍然只复制 `<w:drawing>`

当前简单 Word Fragment（文字、表格）直接深拷贝 XML 通常够用。

但如果组件中以后有：

- 图片；
- 超链接；
- 脚注；
- 批注；
- OLE；
- 外部关系；

仅复制 XML 不够。

还需要同步：

``` text
Relationships
word/media/*
rId
```

第一版组件尽量先限制为：

``` text
文字
普通表格
```

------------------------------------------------------------------------

## 坑 11：组件和模板来自不同样式体系

如果组件使用：

``` text
表题
正文
```

目标模板里同名样式定义不同，粘贴后显示可能变化。

推荐：

``` text
base_template.docx
      ↓
所有 templates
所有 components
```

统一来源。

------------------------------------------------------------------------

## 坑 12：误认为修改组件后已生成文件会自动更新

不会。

正确模型：

``` text
组件 = Source of Truth
最终Word = 生成快照
```

组件修改后：

``` text
重新生成受影响文件
```

------------------------------------------------------------------------

# 23. 下一步最值得做什么

优先完成一个最小 PoC，而不是继续扩大架构。

建议 PoC 同时验证 3 类内容：

### A. Markdown 技术要求

``` text
技术要求.md
# 3 技术要求
        ↓
TECHNICAL_REQUIREMENTS
```

验证：

- H2 → Word 标题2；
- H3 → Word 标题3；
- 正文样式；
- 编号列表；
- 表格；
- 多级编号；
- 目录。

------------------------------------------------------------------------

### B. 引用标准静态组件

``` text
reference_standards.docx
        ↓
REFERENCE_STANDARDS
```

验证：

- 列宽；
- 边框；
- 表头；
- 跨页；
- 字体；
- WPS / Word 兼容。

------------------------------------------------------------------------

### C. 项目进度静态组件

``` text
project_schedule.docx
        ↓
PROJECT_SCHEDULE
```

验证：

- 多段落；
- 首行缩进；
- 左缩进；
- 行距；
- 换行；
- 原文不变。

这三个跑通之后，再把逻辑抽象为统一 Renderer。

------------------------------------------------------------------------

# 24. 最终核心认知

整个系统不应该继续围绕：

> "怎么让 AI 帮我写一个 Word"

来设计。

应该围绕：

> **如何把项目事实、需求、公共内容和 AI 生成内容，以可追溯、可复用、可控制的方式装配成正式 Word 文件。**

最终更像：

``` text
项目知识
+
文档规则
+
静态 Word 组件
+
Agent 生成章节
+
确定性源内容
        ↓
Document Content Model
        ↓
Word Renderer
        ↓
Content Control
        ↓
Word Template
        ↓
正式文件包
```

Word 只是最终渲染层。

Agent 只是内容生成器之一。

真正的核心资产是：

1.  项目知识模型；
2.  文档规则库；
3.  Document / Section / Block Schema；
4.  Word 模板；
5.  Word 组件库；
6.  Renderer；
7.  Requirement → Section 的可追溯关系。
