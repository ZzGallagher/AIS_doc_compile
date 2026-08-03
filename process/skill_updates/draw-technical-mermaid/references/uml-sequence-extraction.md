# UML Sequence Extraction

Use `uml-sequence` when a software function or algorithmic subflow is best explained as time-ordered interactions among concrete modules, runtime objects, data structures, services, algorithm libraries, devices, or stores. Do not use it for static composition, layer ownership, a responsibility-only flow, or physical wiring.

## Reference-Derived Defaults

- Target 3–5 participants and 5–10 messages. Split the scenario before exceeding 8 participants or 24 messages.
- Use equal rectangular participant headers for software collaborators and mirror them at the bottom of the lifelines.
- Use thin light-lavender participant borders and solid lifelines, dark-gray message arrows, solid calls, and dashed returns.
- Keep generous vertical spacing. Place every message label above its arrow and keep labels off lifelines.
- Omit activation bars by default. Add them only when the source makes call scope important.
- Use compact right-side self-messages for an important calculation, transformation, search, filter, render, or state update performed inside one participant.

## Information Extraction

1. Define one scenario boundary: one software function, algorithm chain, or clearly named subflow.
2. Extract only runtime collaborators that send or receive a message. Prefer concrete names such as “视口管理器”, “空间索引”, “矩阵运算库”, or “融合引擎”; omit conceptual categories that never participate.
3. Order participants by causal handoff from left to right. Keep the initiator on the left, then place downstream collaborators in first-use order. Adjust only to reduce crossings without changing semantics.
4. Convert each explicit call, request, event, callback, query, write, result, or notification into one message. Connect the real caller directly to the real callee even when the arrow crosses an intermediate lifeline.
5. Convert an important internal operation into a self-message when its order matters, especially for inverse projection, filtering, matrix calculation, index lookup, prediction, coordinate mapping, or rendering. Do not turn incidental implementation details into self-messages.
6. Preserve source order and explicit technical facts. Retain named data objects, coordinates, units, index values, complexity notation, formulas, or algorithm names when they distinguish the interaction; never derive or invent them.
7. Classify a request or transfer as `sync` unless the source explicitly makes it asynchronous. Classify a returned value, object set, matrix, status, or estimate as `return`.
8. Add `alt`, `opt`, `loop`, or `par` only for an explicit condition, optional path, repetition, or concurrency. Use concise bracketed branch conditions such as `[目标存在]` and `[目标不存在]`.
9. Add a note only for a source constraint that cannot be expressed as a participant or message without changing its meaning.

When the source gives no interaction order, use only directly implied causality. Do not invent middleware, authentication, validation, cache, retry, timeout, acknowledgement, error handling, persistence, or feedback.

## Labels

- Name participants with stable domain nouns, not actions or document headings.
- Write call labels as `动作 + 核心对象`, adding only source-backed parameters: `传入屏幕坐标 (x, y)` or `执行视锥体裁剪算法`.
- Write return labels as `返回 + 结果对象/值`: `返回可视对象子集` or `返回变换矩阵`.
- Write self-message labels as a complete local action: `执行滑动平均滤波算法` or `计算 x'=x·cosθ-y·sinθ`.
- Keep labels normally within 4–22 Chinese characters. Preserve a longer formula or bilingual algorithm name only when it is essential and still fits on one balanced line.
- Do not replace precise input/output labels with vague phrases such as “处理数据”, “执行算法”, or “返回结果”.

## Compression

- Preserve responsibility boundaries and important input/output objects before preserving low-level steps.
- Merge adjacent internal operations only when their intermediate state is irrelevant.
- Keep a directly stated self-calculation; remove decorative start/end events and unstated framework calls first.
- Use one main success path per diagram. Keep an alternate branch when it changes the returned object, state transition, or downstream collaborator.
- Split independent functions into separate diagrams instead of building one long timeline.

## Participant Kinds

- `actor`: a human role or external initiator; use only when the source actually contains one.
- `participant`: a general software module, object, service, library, or pipeline stage.
- `boundary`: a UI, API gateway, adapter, or system boundary.
- `control`: an orchestration or business-control component.
- `entity`: a domain object or state-owning component.
- `database`: a persistent data store.

Kinds other than `actor` use the same restrained rectangular header; keep the kind as semantic metadata rather than adding visible stereotypes.

## Message Kinds and Activations

- `sync`: a blocking request, ordinary call, or direct data transfer.
- `async`: an explicitly asynchronous event, notification, or queued command.
- `return`: a response or returned result; render it dashed.

Use `activate: true` to begin the target participant's activation and `deactivate: true` to close the source participant's activation. Balance all activations. If scope is not explicit or not important, omit both fields.

## Combined Fragments

- Start with `fragment-start` and a stable ID, kind, and first condition or iteration label.
- For `alt`, add `fragment-branch` for each later condition. For `par`, use it for each later parallel lane.
- Close the innermost fragment with `fragment-end` using the same ID.
- Do not add branches inside `opt` or `loop`; keep nesting to at most two levels.

## Visual QA

Verify participant order, top/bottom header mirroring, equal spacing, solid uninterrupted lifelines, correct caller/callee direction, dashed returns, compact self-loops, source-accurate parameters and formulas, balanced optional activations, correctly bounded fragments, and labels that do not overlap arrows, lifelines, notes, fragment tabs, or branch conditions.
