from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


Block = dict[str, Any]


@dataclass
class FillSummary:
    profile: str
    output: Path
    blocks: int
    material_type: str | None = None
    material_kind: str | None = None
    target_tag: str | None = None
    images: int = 0
    figure_captions: int = 0
    table_captions: int = 0
    tables: int = 0
    numbering_instances: int = 0
    reused_leading_heading: bool = False

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["output"] = str(self.output)
        if result["material_type"] is None:
            result["material_type"] = (
                "word" if self.profile == "word" else "markdown"
            )
        return result
