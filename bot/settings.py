"""File locations and settings."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"


def load(path: Path = ROOT / "settings.toml") -> dict:
    with open(path, "rb") as handle:
        return tomllib.load(handle)
