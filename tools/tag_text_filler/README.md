# DOCX Tag 纯文字填充工具

本工具从原有封面填充脚本中提取通用逻辑：读取 UTF-8 JSON，以 JSON
属性名作为 Word 内容控件的精确 Tag，将属性值写入全部同名纯文本内容控件。
工具通过本机 WPS Writer 的 `kwps.Application` 完成写入和保存。

## JSON 格式

JSON 根节点必须是一个非空对象：

```json
{
  "doc_no": "RSC1.AIS.KX",
  "version": "V1.00",
  "project_name": "AIS船舶自动识别系统"
}
```

- 属性名必须与 DOCX 中的 Tag 完全一致。
- 属性值必须是字符串，不能使用数字、布尔值、数组、对象或 `null`。
- 当前工具只处理单行纯文字，值中不能包含回车、换行或制表符。
- 空字符串会写入不可见的零宽空格，避免 WPS 重新显示占位文字。
- JSON 不必列出文档中的全部 Tag；工具只填充 JSON 中列出的 Tag。
- 同一 Tag 在文档中出现多次时，全部实例会写入同一个值。

现有配置文件 `config/cover_data.json` 可以直接使用。

## 人工运行

### 最简单的方式

双击：

```text
tools\tag_text_filler\run_fill_tag_text.cmd
```

输入框支持以下方式：

- 输入一个 DOCX 路径；
- 用英文分号 `;` 分隔多个 DOCX 路径；
- 输入一个目录路径，处理该目录根层的全部 `.docx`，不递归子目录；
- 直接回车，打开 Windows 文件多选窗口。

JSON 路径直接回车时使用 `config\cover_data.json`，输出路径直接回车时写入项目
的 `output\` 目录。也可以把一个或多个 DOCX 同时拖到
`run_fill_tag_text.cmd` 上，再按提示确认 JSON、需要修改的 Tag 和输出路径。
Tag 提示直接回车时处理 JSON 中的全部 Tag。

### PowerShell 命令

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input\封面 - 副本.docx" `
  -JsonPath ".\config\cover_data.json" `
  -OutputPath ".\output\封面_已填充.docx"
```

只修改一个特定 Tag：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input\封面 - 副本.docx" `
  -JsonPath ".\config\cover_data.json" `
  -TargetTag "version" `
  -OutputPath ".\output\封面_仅修改版本.docx"
```

只修改多个特定 Tag：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input\封面 - 副本.docx" `
  -JsonPath ".\config\cover_data.json" `
  -TargetTag "doc_no", "version", "project_name" `
  -OutputPath ".\output\封面_指定字段.docx"
```

`-TargetTag` 支持 PowerShell 字符串数组，也支持用英文分号或逗号分隔。未指定
时保持原有行为，处理 JSON 中的全部 Tag。指定后，只校验、修改并复核所选 Tag；
JSON 中其他字段以及文档中对应的其他控件保持不变。Tag 名区分大小写，且必须
存在于 JSON 中。

处理多个明确文件：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input\封面.docx", ".\input\封面 - 副本.docx" `
  -JsonPath ".\config\cover_data.json" `
  -OutputPath ".\output"
```

处理目录根层的全部 DOCX：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File ".\tools\tag_text_filler\fill_tag_text.ps1" `
  -InputPath ".\input" `
  -JsonPath ".\config\cover_data.json" `
  -OutputPath ".\output"
```

目录模式仅扫描指定目录的根层，不进入子目录，并自动跳过 WPS/Word 生成的
`~$*.docx` 临时锁文件。

可选参数：

- `-TargetTag`：只修改一个或多个指定 Tag；省略时处理 JSON 中全部 Tag。
- `-PromptForTargetTag`：运行时询问 Tag；双击或拖放入口已自动启用。
- `-Visible`：运行时显示 WPS Writer 窗口。
- `-Overwrite`：明确允许覆盖已经存在的输出文件。未指定时，工具自动给输出
  文件追加时间戳，不覆盖原文件。

单文件模式下，`-OutputPath` 可以是具体 `.docx` 或输出目录。多文件模式下，
`-OutputPath` 必须是目录，每个结果命名为 `原文件名_tag_filled.docx`。输入
DOCX 与输出 DOCX 不得是同一路径，源文档不会被保存或覆盖。

## 运行时校验

工具在修改前一次性检查全部选中文档以及本次选中的 Tag：

- 每个 Tag 在文档中至少存在一个控件；
- 每个目标控件均为纯文本内容控件；
- 控件内容没有锁定。

全部文档检查通过后才开始生成输出。每个结果先写入独立临时 DOCX，保存后重新
以只读方式打开，确认 Tag、控件数量和写入文本均保持正确，再移动为最终输出。
任一检查失败时进程返回非零退出码，并给出具体文档和 Tag。

工具只修改 JSON 指定的内容控件文字，不用于富文本章节、表格、图片、编号、
公式或其他复杂对象。
