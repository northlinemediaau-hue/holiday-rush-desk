"""The pinned organiser dataset: where to fetch it and how to check it. Reads config/dataset.json."""
from __future__ import annotations

import hashlib
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.normpath(os.path.join(_HERE, "..", "config", "dataset.json"))


def load_config(path: str | None = None) -> dict:
    with open(path or CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def url_for(cfg: dict, file: str) -> str:
    return cfg["url"].format(commit=cfg["commit"], file=file)


def check_bytes(cfg: dict, file: str, data: bytes) -> str | None:
    """None when the bytes match the pinned size and SHA-256, else a short reason."""
    want = cfg["files"][file]
    if len(data) != want["bytes"]:
        return "%s: %d bytes, expected %d" % (file, len(data), want["bytes"])
    got = hashlib.sha256(data).hexdigest()
    if got != want["sha256"]:
        return "%s: sha256 %s, expected %s" % (file, got, want["sha256"])
    return None
