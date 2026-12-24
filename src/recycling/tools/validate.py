import sys
from pathlib import Path

from ..adapters.registry import ADAPTERS
from ..data import DEFAULT_DATA_DIR, DataError, load


def main() -> int:
    data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DATA_DIR
    try:
        data = load(data_dir, known_adapters=set(ADAPTERS))
    except DataError as e:
        for err in e.errors:
            print(f"ERROR: {err}")
        print(f"{len(e.errors)} error(s)")
        return 1
    for w in data.warnings:
        print(f"WARNING: {w}")
    print(
        f"OK: {len(data.materials)} materials, {len(data.questionnaire.nodes)} questions, "
        f"{len(data.services)} services"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
