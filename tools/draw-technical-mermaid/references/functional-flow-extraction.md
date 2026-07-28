# Flow and Data-Transfer Extraction

Use this same procedure when converting a long feature description into either a compact functional flow or a data-transfer/data-flow diagram. Do not apply a separate extraction or layout method to dataflow.

## Choose the flow scope

Prefer the concrete execution chain when the description contains verbs such as trigger, request, parse, query, extract, calculate, return, render, or display. Treat statements about construction value, operational significance, hardware platforms, performance targets, and technology choices as context unless they change the visible flow.

Build the chain from:

1. User or terminal trigger.
2. Application, gateway, or service request.
3. Persistent store when one participates.
4. Processing that changes permissions, data meaning, or business state.
5. Frontend rendering or visible output.

Stop at the function's actual output. Do not extend the diagram to later benefits such as analysis, command decisions, resource scheduling, reduced workload, or improved efficiency.

## Decide whether a candidate deserves a node

Keep a candidate when at least one is true:

- The responsible actor or subsystem changes.
- The data becomes a materially different business artifact.
- A security or permission boundary is crossed.
- The operation is a named core capability of the feature.
- The step is a user-visible input or output.

Merge or omit a candidate when it is only:

- Transport, return, packaging, serialization, deserialization, or temporary result storage without a new responsibility boundary.
- An internal database detail such as index lookup, FTS, query optimization, or relevance sorting.
- Several consecutive calculations performed by the same engine in one stage.
- A repeated restatement of the final render or display.
- A list of charts or statistics that are parallel content of one result rather than independent processes.

Aim for 5–7 nodes. Use 8–10 only when the description contains additional independent responsibility or security stages.

## Preserve the right information

- Write labels as `主体 + 动作 + 核心对象` when the subject clarifies responsibility.
- Keep business artifacts such as “受控数据子集”, “策略模型”, or “效能比对结果”; avoid unnecessarily low-level terms such as metadata objects or DOM nodes.
- Retain core dimensions when they define the feature, for example “类型、时间、完成率聚合”.
- Retain user-visible or boundary-defining qualifiers such as “本地”, “离线”, “全屏”, “受控”, or “角色化”.
- Avoid repeating scope already established by the feature name; use “目标装备” instead of restating every equipment category.
- Prefer one-line labels of roughly 8–18 Chinese characters. Use one deliberate line break only when necessary.

## Branching

Default to a single vertical chain.

Create a decision only when the description explicitly gives different outcomes or conditions. Create parallel branches only when independent responsibilities truly execute in parallel and remain meaningful as separate paths. Do not branch for several display indicators, chart types, or fields in one result set.

## Responsibility patterns

### Local query and render

`终端触发 → 应用发起查询 → 本地数据库 → 提取业务结果 → 组件渲染 → 屏幕输出`

### Local comparison

`用户选择对象 → 发起检索 → 本地数据库 → 提取指标 → 同阶段标准化与计算 → 图表渲染 → 结果输出`

### Role-controlled aggregation

`访问请求 → 解析身份与角色 → 构建权限查询 → 数据库提取受控子集 → 核心维度聚合 → 前端接收并渲染`

For role-controlled flows, place permission context in the query before data extraction. Do not imply that unauthorized rows are returned and filtered afterward.
