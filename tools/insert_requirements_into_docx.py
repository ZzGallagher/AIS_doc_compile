"""Deprecated entry point; requirements Markdown insertion is disabled."""

from word_template_inserter.cli import requirements_legacy_main


if __name__ == "__main__":
    raise SystemExit(requirements_legacy_main())
