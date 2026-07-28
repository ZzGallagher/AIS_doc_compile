from pathlib import Path
import sys


DIAGRAM_FILES = [
    "power-startup-flow.png",
    "host-communication-flow.png",
    "ais-receive-flow.png",
    "navigation-input-flow.png",
    "ais-transmit-flow.png",
    "transmit-control-flow.png",
    "device-configuration-flow.png",
    "self-test-recovery-flow.png",
]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: prepare_function_design_word_markdown.py INPUT.md OUTPUT.md"
        )
    input_path = Path(sys.argv[1]).resolve()
    output_path = Path(sys.argv[2]).resolve()
    lines = input_path.read_text(encoding="utf-8").splitlines()

    output = []
    in_mermaid = False
    pending_figure = False
    figure_index = 0
    skipped_chapter_heading = False
    for line in lines:
        stripped = line.strip()
        if stripped == "## 系统功能设计" and not skipped_chapter_heading:
            skipped_chapter_heading = True
            continue
        if stripped == "```mermaid":
            if in_mermaid or pending_figure:
                raise SystemExit("Unexpected nested or adjacent Mermaid block")
            in_mermaid = True
            continue
        if in_mermaid:
            if stripped == "```":
                in_mermaid = False
                pending_figure = True
            continue
        if pending_figure:
            if not stripped:
                continue
            if not stripped.startswith("图 "):
                raise SystemExit(
                    f"Expected figure caption after Mermaid block, got: {stripped}"
                )
            if figure_index >= len(DIAGRAM_FILES):
                raise SystemExit("More Mermaid blocks than configured diagrams")
            image_source = (
                "../diagrams/system-functions/" + DIAGRAM_FILES[figure_index]
            )
            output.extend(
                [
                    f"![{stripped}]({image_source})",
                    "",
                    f"((图: {stripped}))",
                    "",
                ]
            )
            figure_index += 1
            pending_figure = False
            continue
        output.append(line)

    if in_mermaid or pending_figure:
        raise SystemExit("Unclosed Mermaid block or missing figure caption")
    if figure_index != len(DIAGRAM_FILES):
        raise SystemExit(
            f"Expected {len(DIAGRAM_FILES)} diagrams, converted {figure_index}"
        )
    if not skipped_chapter_heading:
        raise SystemExit("Expected chapter heading '## 系统功能设计' was not found")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    print(f"Prepared Word Markdown with {figure_index} PNG figure references")


if __name__ == "__main__":
    main()
