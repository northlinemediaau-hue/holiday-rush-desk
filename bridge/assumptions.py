"""Reads config/product_assumptions.json, the one file of Layer 2 guesses."""
from __future__ import annotations

import json
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PATH = os.path.join(ROOT, "config", "product_assumptions.json")

_cache = None


def load(path: str | None = None) -> dict:
    global _cache
    if path is not None:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    if _cache is None:
        with open(PATH, encoding="utf-8") as f:
            _cache = json.load(f)
    return _cache


def root_path(rel: str) -> str:
    return os.path.join(ROOT, *rel.split("/"))
