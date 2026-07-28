---
name: draw-technical-mermaid
description: Generate standardized Chinese technical diagrams from project or feature descriptions, delivering Mermaid source, a Word-ready PNG, and an editable draw.io file. Use for pure-software layered architecture, hardware-software component topology, functional process diagrams, and data-transfer/data-flow diagrams with restrained grayscale styling.
---

# Draw Technical Mermaid

Create compact technical illustrations with a fixed visual language. Use the bundled renderer so Mermaid, PNG, and draw.io outputs are generated from the same validated model.

## Workflow

1. Classify the request:
   - `software-architecture`: software layers, business domains, modules, services, middleware, databases, and infrastructure.
   - `hardware-software-architecture`: equipment, boards, enclosures, power, antennas, interfaces, cables, external devices, installation positions, and physical interconnections.
   - `architecture`: backward-compatible alias for `software-architecture`; use an explicit architecture type for new diagrams.
   - `flow` or `dataflow`: user actions, business steps, validation, collection, storage, transmission, transformation, analysis, and output. Treat both types identically for extraction, compression, shapes, branching, and layout; retain the type only as semantic metadata.
2. Read [references/style-guide.md](references/style-guide.md).
3. Read the type-specific extraction rules before selecting nodes:
   - For `software-architecture`, read [references/software-architecture.md](references/software-architecture.md).
   - For `hardware-software-architecture`, read [references/hardware-software-architecture.md](references/hardware-software-architecture.md).
   - For `flow` or `dataflow`, read [references/functional-flow-extraction.md](references/functional-flow-extraction.md).
4. Read [references/spec-format.md](references/spec-format.md), then create one UTF-8 JSON specification per requested diagram.
5. Keep the model small:
   - Pure-software architecture: normally 8–25 nodes and at most 8 layer groups.
   - Hardware-software architecture: normally 6–25 component nodes and at most 10 nested containers.
   - Functional flow or dataflow: normally 5–7 nodes and at most 10.
   - Use one responsibility stage per node.
   - For flow/dataflow labels, prefer a complete `主体 + 动作 + 核心对象` phrase of 8–18 Chinese characters. Prefer one line; use at most two balanced lines.
   - Use `database` only for persistent stores and `decision` only for real branching.
6. Render each specification:

   ```powershell
   python scripts/render_diagram.py <spec.json> --output-dir <output-dir> --basename <file-name>
   ```

7. Inspect every PNG visually. Revise the JSON and rerender if text is cramped, arrows overlap labels, groups are unbalanced, the main reading direction is unclear, or a simple flow is unnecessarily tall or wide.
8. Return for every diagram:
   - A fenced `mermaid` block containing the complete generated `.mmd` content.
   - A clickable link to the `.mmd` file.
   - A clickable link to the editable `.drawio` file.
   - The PNG rendered inline with an absolute path.

## Output Rules

- Always generate `.mmd`, `.png`, and `.drawio`; never return only one format.
- Use Chinese labels unless the user requests another language.
- Use stable ASCII IDs such as `N01`, `N02`, and `G01`; never use business text as an ID.
- Preserve a single top-to-bottom reading direction for pure-software architecture, flow, and dataflow. Use explicit free coordinates for hardware-software topology.
- For functional flow and dataflow, default to one compact vertical chain. Create a branch only for an explicit condition or truly independent parallel responsibilities.
- Use rectangular process nodes for flow/dataflow steps and a cylinder for a persistent database. Do not add rounded start/end shapes unless the requested notation requires them.
- Prefer straight or orthogonal arrows and avoid decorative icons, gradients, shadows, and multiple colors.
- Route convergence and fan-out through a clear channel between rows or groups; never overlap a connector bus with a group border.
- Do not include the editing-grid background visible in the references.
- Keep the external diagram title out of the image; Word captions should carry the figure title.
- A hardware system or enclosure name may appear as an internal boundary heading; this is not an external diagram title.
- Default PNG output to white background, 2× raster scale, and 180 DPI.
- When the user requests several diagrams, use a separate JSON, `.mmd`, and `.png` basename for each.

## Renderer

`scripts/render_diagram.py` validates the restricted model, writes standard Mermaid flowchart syntax, draws the PNG with Pillow, and creates uncompressed native draw.io XML. It deliberately avoids Mermaid CLI, Chromium, ELK, and a general Mermaid parser.

Use `--font <path>` only when the default Chinese-font discovery is insufficient. Use `--scale 3` for unusually large Word figures.

The renderer automatically applies the same compact profile to ungrouped, branch-free functional flows and dataflows while keeping the 22 px font.

Treat JSON as the source of truth. For pure-software architecture, flow, and dataflow, keep Mermaid, PNG, and draw.io visually aligned. For complex hardware-software architecture, treat draw.io coordinates and port routing as authoritative; Mermaid is a semantic preview whose automatic layout may differ. If a manually edited draw.io file becomes authoritative, export the final PNG from draw.io and do not claim that it still exactly matches the Mermaid source.
