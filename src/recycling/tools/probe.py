"""Live-test one adapter: python -m recycling.tools.probe <service-id> <postcode> [address-substring]

Makes real requests to the council. Use sparingly."""
import sys

from ..adapters.base import AdapterError
from ..adapters.registry import ADAPTERS
from ..data import load
from ..postcodes import council_for_postcode, normalise


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    sid, postcode = sys.argv[1], normalise(sys.argv[2])
    needle = sys.argv[3].lower() if len(sys.argv) > 3 else ""
    if postcode is None:
        print("bad postcode")
        return 2
    data = load(known_adapters=set(ADAPTERS))
    svc = data.services[sid]
    area = council_for_postcode(postcode)
    gss = area.gss if area else None
    print(f"postcodes.io: {postcode} -> {gss} (service for it: {getattr(data.service_for_gss(gss), 'id', None)})")
    if not svc.lookup:
        print("service has no lookup adapter")
        return 0
    adapter = ADAPTERS[svc.lookup.adapter]
    try:
        addresses = adapter.find_addresses(postcode)
        print(f"{len(addresses)} addresses; first 5: {addresses[:5]}")
        pick = next((a for a in addresses if needle in a.label.lower()), None) if addresses else None
        if pick is None:
            return 1
        print(f"using {pick}")
        collections = adapter.get_collections(pick.uprn)
    except (AdapterError, NotImplementedError) as e:
        print(f"FAILED: {e}")
        return 1
    for c in collections[:12]:
        mapped = svc.lookup.streams_for(c.round_label) or None
        print(f"  {c.date}  {c.round_label!r:32} -> stream {mapped}")
    unmapped = {c.round_label for c in collections} - set(svc.lookup.rounds)
    if unmapped:
        print(f"UNMAPPED round labels (add to lookup.rounds): {sorted(unmapped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
