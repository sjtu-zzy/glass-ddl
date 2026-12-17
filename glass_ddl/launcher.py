"""Frozen executable entrypoint for PyInstaller."""

from glass_ddl.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
