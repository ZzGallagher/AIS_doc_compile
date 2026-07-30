# DOCX Tag 递归扫描工具

工具名称：`docx_tag_scanner`。

它从 DOCX 的 OOXML 内容控件中查找 `w:tag/@w:val`，按 Tag 完全匹配，递归扫描指定目录及其子目录中的所有 `.docx` 文件。默认跳过 Word/WPS 生成的临时锁定文件 `~$*.docx`。

## 双击版 EXE

双击 `dist\DOCX_Tag_Scanner.exe` 后，在输入框中粘贴一个或多个 Tag。多个 Tag 可以用英文/中文逗号、分号或换行分隔。程序会自动扫描 **EXE 所在目录及其子目录**，默认只显示命中的文件；勾选“显示未命中的文件”可以查看 0 次结果。

## 用法

在项目根目录执行：

```powershell
python -m tools.docx_tag_scanner architecture_composition
```

默认扫描当前目录，并显示每个 DOCX 的匹配次数。指定其他目录：

```powershell
python -m tools.docx_tag_scanner architecture_composition --root ".\input"
```

只显示包含目标 Tag 的文件：

```powershell
python -m tools.docx_tag_scanner architecture_composition --matches-only
```

需要供其他脚本使用时，可输出 JSON：

```powershell
python -m tools.docx_tag_scanner architecture_composition --json
```

退出码为 `0` 表示扫描完成；目录中存在无法读取的 DOCX 时返回 `1`，参数或扫描目录无效时返回 `2`。读取失败的文件会继续显示在结果中，不会中断其他文件的扫描。
