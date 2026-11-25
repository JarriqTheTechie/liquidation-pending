"""Rebuild the watercolor road painting and its fine relief without exporting the rest of the market."""

from .market_watercolor import OUT, ground_maps


def bake() -> None:
    OUT.mkdir(exist_ok=True, parents=True)
    ground_maps()


if __name__ == "__main__":
    bake()
