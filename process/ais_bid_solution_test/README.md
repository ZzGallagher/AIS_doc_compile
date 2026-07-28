# AIS 投标技术方案测试过程目录

本目录保存本次 Word 模板自动填充测试的过程文件，不保存人工维护的固定输入。

## 文件分工

- `markdown/`：LLM 生成并经过人工审阅的结构化 Markdown。
- `diagrams/`：技术图的 JSON 规格、Mermaid 源码、Word 用 PNG 和 draw.io 文件。
- `intermediate/`：各插入步骤生成的临时 DOCX。
- `qa/`：页面渲染和结构检查结果。

固定输入统一放在项目根目录的 `config/`：

- `reference_standards.docx`
- `technical_requirements.md`

最终生成的 Word 文档写入项目根目录的 `output/`，不覆盖原始模板。
