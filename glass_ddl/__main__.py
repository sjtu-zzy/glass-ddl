"""Module entrypoint for `python -m glass_ddl`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
