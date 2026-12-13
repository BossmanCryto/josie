#!/usr/bin/env python3
"""Interactive Firecrawl search. Success requires an actual API response."""
from josie_live import run


def ignite_firecrawl():
    return run(["search"])


if __name__ == "__main__":
    raise SystemExit(ignite_firecrawl())
