"""Table of materials against services: which rules exist, which fall back to general guidance."""
from ..adapters.registry import ADAPTERS
from ..data import load


def main() -> int:
    data = load(known_adapters=set(ADAPTERS))
    ids = list(data.services)
    print(f"{'material':26}" + "".join(f"{i[:10]:>12}" for i in ids))
    for mid in data.materials:
        row = "".join(f"{(data.services[i].rules[mid].route if mid in data.services[i].rules else '-'):>12}" for i in ids)
        print(f"{mid:26}{row}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
