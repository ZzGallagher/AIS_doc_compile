# AIS 国标审核文件目录说明

## 目录结构

- `input/`：待处理的原始文档、文档模板和输入资料。
- `output/`：脚本生成的文档结果。
- `scripts/`：WPS 外部 JavaScript、PowerShell 等操作脚本。
- `config/`：项目 JSON 数据、引用标准表等可复用配置资源。
- `docs_spec/`：每个需要撰写的技术文档单独的说明文件。
- `455海图/`：原有业务子目录，保持不变。
- `.qa/`：打印渲染和版式检查产生的内部文件，已加入 Git 忽略。

## 默认运行方式

填充封面：

```powershell
cscript.exe //nologo //E:JScript ".\scripts\wps_fill_cover_from_json.js"
```

插入引用标准表：

```powershell
cscript.exe //nologo //E:JScript ".\scripts\insert_reference_standards.js"
```

脚本会自动从 `input/` 和 `config/` 读取文件，并将结果写入 `output/`。如果同名输出已经存在，脚本会自动追加时间戳，不会覆盖已有文件。
