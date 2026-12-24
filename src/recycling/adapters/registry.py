from .base import Adapter
from .bexley import Bexley
from .cornwall import Cornwall
from .greater_cambridge import GreaterCambridge
from .hackney import Hackney

# Add a council: write data/services/<id>.yaml, then add one line here if it has a lookup.
ADAPTERS: dict[str, Adapter] = {
    "cornwall": Cornwall(),
    "greater-cambridge": GreaterCambridge(),
    "hackney": Hackney(),
    "bexley": Bexley,
}
