# Document Agent 资产盘点

当前阶段只实现只读资产盘点，不调用模型，也不修改模板、配置或正式文档。

在项目根目录执行：

```powershell
python -m tools.document_agent inventory
```

当前工程默认将 `output/` 视为模板候选目录，将 `docs_spec/` 视为 Prompt 目录，将
`config/` 视为人工组件目录。结果写入 `process/document_agent_inventory/`：

- `templates.json`
- `tags.json`
- `prompts.json`
- `components.json`
- `untagged_content_controls.json`
- `unresolved_mappings.json`

可以通过 `--template-root`、`--prompt-root`、`--component-root` 和 `--output-dir`
显式覆盖目录。映射只采用规范化后的精确名称匹配，不进行模糊或语义推断。
