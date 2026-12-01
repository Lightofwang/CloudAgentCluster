#!/usr/bin/env python3
"""Reset FactoryFloor SQLite database to deterministic demo seed state."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db import get_db_path, reset_demo_data


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reset FactoryFloor SQLite database to deterministic demo state."
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional SQLite DB path override (defaults to FACTORYFLOOR_DB_PATH or ./factoryfloor.db).",
    )
    args = parser.parse_args()
    target = get_db_path(args.db_path)
    reset_demo_data(target)
    print(f"Reset deterministic demo state at: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
