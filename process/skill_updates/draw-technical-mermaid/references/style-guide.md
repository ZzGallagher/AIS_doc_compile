# Style Guide

## Extracted Reference Characteristics

1. Reference 1: three horizontal layers; two sources converge on a central database, then fan out through algorithms to three presentation outputs.
2. Reference 2: five vertically stacked system layers; each layer contains a compact horizontal module grid with only a few representative inter-layer arrows.
3. Reference 3: six equal rectangular steps in a centered top-to-bottom functional pipeline.
4. Reference 4: five equal rectangular steps describing risk discovery and closure as one clear main path.
5. Reference 5: seven-stage signal/data-processing chain; longer technical labels use deliberate two-line wrapping.
6. Reference 6: four stacked zones; data extraction and normalization feed two parallel calculations and two parallel result views.
7. Reference 7: command input enters one processing core, then fans out to a business database, audit log, and terminal output.
8. Reference 8: desktop packaging, physical transport, and mobile restoration are separated into three large zones; database cylinders distinguish persistent storage.
9. Reference 9: request, authentication, permission filtering, database extraction, aggregation, and chart rendering form a six-stage data path.

## Shared Visual Language

- Use white canvas without the editor grid.
- Use light-gray groups and near-white nodes.
- Use medium-gray 1–2 px borders, black text, and black arrows.
- Center node text horizontally and vertically; place group headings in the upper-left header area so entry connectors remain unobstructed.
- Use Microsoft YaHei at 22 px by default, with Chinese sans-serif fallbacks.
- Keep generous whitespace and visibly separate layers.
- Avoid legends, icons, saturated colors, shadows, and decorative backgrounds.
- Wrap long labels into two balanced lines; avoid three or more lines.

## Architecture

Architecture has two distinct visual grammars. Do not mix them.

### Pure-software architecture

- Use vertically stacked layer groups and compact module grids.
- Put 2–5 peer modules on one row and wrap larger layers to two rows.
- Use rectangular nodes by default; use database cylinders only for persistent stores.
- Treat containment as primary and show only essential module dependencies.
- Prefer layer-to-layer anchors or a few representative relationships over dense cross-links.
- Read [software-architecture.md](software-architecture.md) for extraction and layout rules.

### Hardware-software architecture

- Use nested system, enclosure, cabinet, and functional-unit boundaries.
- Place components and external devices with explicit free coordinates.
- Attach every power, communication, control, RF, and test edge to a named node port.
- Keep independent connections separate; never create a shared bus merely to simplify routing.
- Use ordinary rectangles for components and external equipment.
- Mark `inferred: true` engineering-completion nodes with a dashed border.
- Treat draw.io and PNG coordinates as authoritative; Mermaid is a semantic preview.
- Read [hardware-software-architecture.md](hardware-software-architecture.md) for extraction and topology rules.

## Functional Flow and Data Flow

- Use a centered, compact top-to-bottom main chain.
- Target 5–7 nodes for a straightforward execution flow.
- Use equal-width rectangular process nodes.
- Arrange collection, processing, storage, transmission, and presentation in causal order when the request is described as data transfer.
- Use a diamond only when the source description explicitly contains a condition with multiple outcomes.
- Label branches with concise outcomes such as “是/否” or “通过/不通过”.
- Do not create branches merely because a result contains several statistics, charts, or content categories.
- Keep responsibility boundaries such as terminal/user, application or gateway, persistent store, core processing, frontend component, and visible output.
- Merge consecutive operations performed by the same responsibility stage when the intermediate state is not important to the user.
- End at the actual functional output. Do not append downstream benefits such as decision support, efficiency improvement, or resource scheduling.
- Keep the main path visually dominant.
- Use cylinders to make persistent stores immediately recognizable.
- Draw fan-in and fan-out through an explicit routing channel in the whitespace between rows or groups; do not use a group border as a connector.
- Use bidirectional arrows only when the description explicitly states two-way synchronization or feedback.

## UML Sequence Diagram

- The six sequence references use 3–5 concrete software collaborators, normally 5–10 messages, and no decorative start/end nodes.
- References 1–5 alternate direct calls with dashed result returns and retain precise objects such as visible-object sets, coordinates, matrices, color indices, and candidate sets.
- References 1–4 use self-messages for important local work such as GPU submission, matrix calculation, spatial filtering, coordinate mapping, smoothing, and rendering.
- Reference 5 allows a direct arrow to cross intermediate lifelines when the source module calls a later algorithm directly.
- Reference 6 uses one `alt` frame for an explicit existence condition, with bracketed branch labels and branch-specific internal computation.
- Arrange participants by causal handoff from left to right; use first-use order for downstream modules to reduce crossings.
- Use rectangular participant headers for software collaborators and mirror them at the bottom. Use actor notation only for a real human or external initiating role.
- Use near-white lavender participant boxes, thin lavender borders and solid lifelines, dark-gray text and message arrows, and a white canvas.
- Keep lifelines vertical, equal-spaced, and visually lighter than message arrows. Do not use dashed lifelines.
- Preserve time from top to bottom. Keep messages horizontal except for compact right-side self-calls.
- Place labels above arrows. Preserve explicit coordinates, formulas, complexity, indices, and algorithm names when they remain legible.
- Use solid filled-arrow messages for synchronous calls, solid open-arrow messages for asynchronous events, and dashed filled-arrow messages for returns.
- Omit activation bars by default; show them only when call scope is source-backed and important, then close every activation.
- Use restrained framed regions for `alt`, `opt`, `loop`, and `par`. Show the fragment operator in a small upper-left tab and place bracketed conditions near the top center of each branch.
- Limit notes to constraints that cannot be represented as interactions.
- Keep one function or algorithmic scenario per diagram and split long timelines before labels become crowded.
- Read [uml-sequence-extraction.md](uml-sequence-extraction.md) for extraction and compression rules.
