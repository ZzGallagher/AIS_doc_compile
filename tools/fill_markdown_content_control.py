"""Backward-compatible entry point for the generic insertion profile."""

from word_template_inserter.cli import generic_legacy_main


if __name__ == "__main__":
    raise SystemExit(generic_legacy_main())
