# Draw Technical Mermaid

`draw-technical-mermaid` 用于把项目描述或软件功能描述整理为统一风格的中文技术图，并同时生成：

- Mermaid 源码 `.mmd`
- Word 可用 PNG `.png`
- 可编辑 draw.io 文件 `.drawio`

Codex 的机器入口是 `SKILL.md`；本 README 用于人工查看能力范围和使用方式。

## 支持的图类型

- `software-architecture`：纯软件分层架构图
- `hardware-software-architecture`：硬件—软件组件拓扑图
- `flow`：功能流程图
- `dataflow`：数据传递或数据流图
- `uml-sequence`：UML 时序图

## UML 时序图默认规则

- 每张图聚焦一个软件功能或算法子流程。
- 通常保留 3–5 个具体参与者和 5–10 条消息。
- 实线表示调用，虚线表示返回；重要内部算法使用右侧自调用。
- 保留来源明确的数据对象、坐标、参数、复杂度、公式和算法名称。
- 参与者框在顶部和底部镜像，生命线使用浅紫色实线，消息使用深灰色箭头。
- 默认不画激活条；`alt`、`opt`、`loop`、`par` 只用于来源明确的结构。
- 不补造鉴权、缓存、重试、超时、中间件、异常分支或其他项目事实。

详细规则见：

- `references/uml-sequence-extraction.md`
- `references/style-guide.md`
- `references/spec-format.md`

## 使用方法

先按 `references/spec-format.md` 创建 UTF-8 JSON 规格，然后执行：

```powershell
python scripts/render_diagram.py <spec.json> `
  --output-dir <output-dir> `
  --basename <file-name>
```

仅校验规格：

```powershell
python scripts/render_diagram.py <spec.json> --validate-only
```

默认 PNG 为白色背景、2× 栅格比例和 180 DPI。生成后必须目视检查文字裁切、标签重叠、箭头方向、生命线、分支范围、自调用和上下参与者框。

## 目录说明

- `SKILL.md`：Codex 工作流和输出约束
- `references/`：各类技术图的信息提炼、样式和 JSON 规格
- `scripts/render_diagram.py`：统一验证和渲染入口
- `assets/theme.json`：颜色、字体、间距和时序图版式主题
- `agents/openai.yaml`：Codex 界面元数据
