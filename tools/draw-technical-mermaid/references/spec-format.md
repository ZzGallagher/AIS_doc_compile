# Diagram Specification

Create one UTF-8 JSON object per diagram.

## Fields

```json
{
  "name": "stable-file-basename",
  "type": "software-architecture | hardware-software-architecture | flow | dataflow",
  "direction": "TB",
  "groups": [
    {
      "id": "G01",
      "label": "显示名称",
      "order": 1,
      "parent": null,
      "layout": "stacked | freeform",
      "x": 40,
      "y": 40,
      "width": 800,
      "height": 500
    }
  ],
  "nodes": [
    {
      "id": "N01",
      "label": "名称",
      "details": "可选的核心职责",
      "shape": "process | rounded | database | decision | terminal",
      "group": "G01",
      "rank": 0,
      "row": 0,
      "column": 0,
      "x": 100,
      "y": 120,
      "width": 240,
      "height": 90,
      "inferred": false,
      "ports": [
        { "id": "power", "side": "left | right | top | bottom", "offset": 0.5, "type": "power" }
      ]
    }
  ],
  "edges": [
    {
      "from": "N01.power",
      "to": "N02.power",
      "label": "可选",
      "kind": "normal | bidirectional | none",
      "style": "solid | dashed",
      "relation": "dependency | power | communication | control | rf | test | mechanical | containment",
      "route": "orthogonal",
      "points": [
        { "x": 360, "y": 160 }
      ]
    }
  ],
  "layer_edges": [
    { "from": "G01", "to": "G02", "label": "可选", "style": "solid | dashed" }
  ]
}
```

Only `name`, `type`, `nodes`, and `edges` are required.

- `architecture` remains a backward-compatible alias for `software-architecture`.
- `direction` is fixed to `TB` for software architecture, flow, and dataflow. Use `FREE` or omit it for hardware-software architecture.
- For software architecture, use `row` and `column` for deliberate grids. `rank` remains supported as a backward-compatible row override.
- For hardware-software architecture, give groups and nodes explicit absolute coordinates. A node may remain outside all groups.
- Group coordinates are absolute even when `parent` declares a nested container.
- Use `details` for a concise second text level.
- Use `inferred: true` only for optional engineering completion.
- Edge endpoints may be node IDs or `NODE.PORT` references.
- `points` are optional absolute waypoints used by the authoritative draw.io and PNG orthogonal route.
- Use `layer_edges` only for software layer-to-layer backbone connections.

The renderer uses this JSON as the source of truth and creates matching `.mmd`, `.png`, and editable `.drawio` files. For flow/dataflow and pure-software module edges, fan-in and fan-out routing is calculated automatically; do not add artificial junction nodes merely to control line placement. Hardware-software edges remain independent and are never merged into an implied shared bus.

An ungrouped `flow` or `dataflow` whose nodes form one branch-free chain automatically uses the same compact Word layout profile. Do not insert manual ranks or forced line breaks merely to control its spacing.

## Pure-Software Architecture Example

```json
{
  "name": "review-system-architecture",
  "type": "software-architecture",
  "groups": [
    { "id": "G01", "label": "接入层", "order": 1 },
    { "id": "G02", "label": "核心业务层", "order": 2 },
    { "id": "G03", "label": "数据层", "order": 3 }
  ],
  "nodes": [
    { "id": "N01", "label": "桌面端", "details": "深度检索/报表生成", "group": "G01", "row": 0, "column": 0 },
    { "id": "N02", "label": "移动端", "details": "离线态势伴随", "group": "G01", "row": 0, "column": 1 },
    { "id": "N03", "label": "资料库服务", "details": "体系映射/跨端序列化", "group": "G02", "row": 0, "column": 0 },
    { "id": "N04", "label": "综合态势处理", "details": "OLAP/RBAC/态势渲染", "group": "G02", "row": 0, "column": 1 },
    { "id": "N05", "label": "金仓数据库", "shape": "process", "group": "G03", "row": 0, "column": 0 }
  ],
  "edges": [
    { "from": "N01", "to": "N03" },
    { "from": "N02", "to": "N04" },
    { "from": "N03", "to": "N02", "label": "离线数据包", "style": "dashed" }
  ],
  "layer_edges": [
    { "from": "G01", "to": "G02" },
    { "from": "G02", "to": "G03" }
  ]
}
```

## Hardware-Software Architecture Example

```json
{
  "name": "ais-device-architecture",
  "type": "hardware-software-architecture",
  "direction": "FREE",
  "canvas": { "width": 1000, "height": 720 },
  "groups": [
    { "id": "G01", "label": "AIS船舶自动识别系统", "x": 40, "y": 40, "width": 650, "height": 620 },
    { "id": "G02", "label": "AIS功能单元", "parent": "G01", "x": 160, "y": 100, "width": 400, "height": 500 }
  ],
  "nodes": [
    {
      "id": "N01",
      "label": "AIS核心板",
      "details": "AIS信号处理/AIS收发控制",
      "group": "G02",
      "x": 250,
      "y": 150,
      "ports": [
        { "id": "power", "side": "left", "offset": 0.7, "type": "power" },
        { "id": "ttl", "side": "bottom", "type": "communication" },
        { "id": "rf", "side": "right", "type": "rf" }
      ]
    },
    {
      "id": "N02",
      "label": "AIS天线",
      "x": 780,
      "y": 160,
      "ports": [
        { "id": "rf", "side": "left", "type": "rf" }
      ]
    }
  ],
  "edges": [
    {
      "from": "N01.rf",
      "to": "N02.rf",
      "label": "射频信号：接收/发射",
      "kind": "bidirectional",
      "relation": "rf",
      "route": "orthogonal"
    }
  ]
}
```

## Functional Flow Example

```json
{
  "name": "material-review-flow",
  "type": "flow",
  "nodes": [
    { "id": "N01", "label": "提交审核材料", "shape": "process" },
    { "id": "N02", "label": "材料完整性校验", "shape": "decision" },
    { "id": "N03", "label": "执行规则审核", "shape": "process" },
    { "id": "N04", "label": "生成审核结论", "shape": "process" }
  ],
  "edges": [
    { "from": "N01", "to": "N02" },
    { "from": "N02", "to": "N03", "label": "通过" },
    { "from": "N03", "to": "N04" }
  ]
}
```

## Data-Flow Example

```json
{
  "name": "ais-data-transfer",
  "type": "dataflow",
  "nodes": [
    { "id": "N01", "label": "AIS信号接收", "shape": "process" },
    { "id": "N02", "label": "解调与报文解析", "shape": "process" },
    { "id": "N03", "label": "结构化数据存储", "shape": "database" },
    { "id": "N04", "label": "态势数据服务", "shape": "process" },
    { "id": "N05", "label": "前端态势展示", "shape": "process" }
  ],
  "edges": [
    { "from": "N01", "to": "N02" },
    { "from": "N02", "to": "N03" },
    { "from": "N03", "to": "N04" },
    { "from": "N04", "to": "N05" }
  ]
}
```
