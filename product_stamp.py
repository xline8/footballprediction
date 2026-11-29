"""Generation-time stamps for published product files."""

import json
import time


def stamp_product(path):
    """Write the UTC generation epoch beside a published product."""
    with open(path + ".meta.json", "w", encoding="utf-8") as f:
        json.dump({"generated_at_utc": time.time()}, f)

