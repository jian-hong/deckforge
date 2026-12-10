"""Allow `python -m deckforge` CLI invocations."""

from deckforge.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
