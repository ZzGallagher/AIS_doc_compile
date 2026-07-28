# Hardware-Software Architecture

Use these rules only for `hardware-software-architecture`.

## Extract

Identify, in order:

1. The whole-system boundary.
2. Enclosures, cabinets, functional units, and other nested containers.
3. Internal hardware and software components.
4. External equipment, external power, antennas, hosts, and test objects.
5. Installation relations such as inside, outside, independently placed, or adjacent.
6. Power, communication, control, RF, test, and mechanical connections.
7. A concise core function for each component.

Discard performance and construction prose that does not change the topology. Split external objects when they use different interfaces or connect to different internal components.

Convert ordinary power cables, TTL lines, Ethernet cables, antenna feeders, cable networks, and test lines into edges and edge labels rather than nodes.

## Optional engineering completion

Add an unmentioned standard component only when a provided reference or hardware specification supports it, or when it is required to realize an explicitly stated interface. Otherwise do not infer it.

Set `inferred: true` on every added component. The renderer marks inferred nodes with a dashed border so they remain reviewable.

## Containers and placement

- Use nested groups for system, enclosure, functional unit, and subsystem boundaries.
- Do not repeat an enclosure as a normal node when it already exists as a container.
- Use explicit `x`, `y`, `width`, and `height` coordinates.
- Place external equipment nearest to its corresponding interface rather than in a generic external layer.
- Keep independently installed equipment outside its cabinet or system boundary.

## Ports and edges

- Define separate named ports for power, communication, control, RF, and test interfaces.
- Connect edges to `NODE.PORT`, never to a generic node endpoint when the node has several interface types.
- Use one-way arrows for power and directed commands.
- Use bidirectional arrows for two-way communication and RF receive/transmit.
- Use `kind: "none"` for a mechanical line without direction.
- Set `relation` to `power`, `communication`, `control`, `rf`, `test`, `mechanical`, or `containment`.
- Use `style: "dashed"` only when the source meaning is auxiliary, inferred, or explicitly dashed.
- Use explicit orthogonal `points` when automatic routing could cross another component or imply a false shared bus.
- Never merge independent edges into a shared bus unless the specification explicitly declares that bus.

## Labels

Keep voltage, protocol, signal meaning, or control content on the edge when it distinguishes the connection, for example:

- `DC 12V供电`
- `TTL通信`
- `射频信号：接收/发射`
- `以太网：通信、控制、导航数据`

Use `label` for the component name and `details` for its core function.

## Output authority

Treat the JSON coordinate and port model as the source of truth. Generate PNG and draw.io from those exact coordinates. Treat Mermaid as a semantic preview: it must preserve nodes, nested boundaries, edge labels, and direction, but its automatic placement need not match draw.io.

## Review

Check nested containment, inside/outside placement, external-object separation, complete power and signal connections, unique edge endpoints, correct arrow direction, port separation, edge-label placement, and absence of false shared buses.
