# Pure-Software Architecture

Use these rules only for `software-architecture` and the backward-compatible `architecture` alias.

## Extract

Identify, in order:

1. Explicit software layers.
2. Explicit business domains, modules, services, middleware, databases, and infrastructure components.
3. One to three distinguishing responsibilities for each core module.
4. Explicit module dependencies, calls, hosting relations, and distinctive data paths.

Discard construction background, business value, detailed performance targets, compliance prose, browser versions, and implementation details that do not change the architecture.

Do not invent umbrella components such as a unified entry or centralized support service unless the description names them as components. Do not create artificial junction nodes for routing.

## Preserve information

- Keep explicitly enumerated core modules instead of merging unrelated responsibilities to meet a low node limit.
- Use `label` for the module name and optional `details` for one to three concise capabilities.
- Prefer 8–15 nodes for a simple architecture and 12–25 for a normal layered architecture.
- Keep key technologies only when they explain structure or responsibility.

## Layout

- Stack layers from presentation or access at the top to infrastructure at the bottom.
- Convert a bottom-up narrative into this visual order unless the user requests otherwise.
- Put 2–5 peer modules on one row.
- Wrap 5–8 modules into a two-row grid.
- Use explicit `row` and `column` only for a deliberate grid or internal dependency.
- Keep layer boxes compact and approximately equal in width.

## Relationships

- Treat containment as the primary architecture relation.
- When only layer dependency matters, use `layer_edges` instead of connecting representative modules.
- Draw module-level edges only for explicit or indispensable relationships.
- Preserve distinctive paths such as offline packages with a concise edge label.
- Use solid edges for calls, dependencies, and hosting; use dashed edges for synchronization, offline packages, and auxiliary integration.

## Shapes

- Default software modules, technology products, middleware, and database products to rectangles.
- Use a database cylinder only when the node represents the persistent store itself.
- Do not infer a cylinder merely from a product name containing “数据库”.
- Do not use decision diamonds.

## Review

Check that the result retains core modules and responsibilities, adds no inferred components, does not resemble a business process, uses only necessary arrows, and contains no connector crossing through a node, heading, or layer border.
