"""The weather source: Open-Meteo, with a recorded response used automatically when there is no internet.

Open-Meteo is free for non-commercial use under CC BY 4.0 and needs no key. We ask for UTC times
(timezone=GMT) so no local time ever has to be converted. The default Python client is used; no
special headers are set. Attribution: Weather data by Open-Meteo.com, https://open-meteo.com/
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from . import assumptions


def build_url(lat: float, lon: float, cfg: dict | None = None) -> str:
    w = (cfg or assumptions.load())["weather"]
    q = dict(w["params"])
    q["latitude"] = "%.5f" % lat
    q["longitude"] = "%.5f" % lon
    return w["url"] + "?" + urllib.parse.urlencode(q, safe=",")


def fetch_live(lat: float, lon: float, cfg: dict | None = None, opener=None) -> dict:
    cfg = cfg or assumptions.load()
    url = build_url(lat, lon, cfg)
    open_ = opener or urllib.request.urlopen
    with open_(url, timeout=cfg["weather"]["timeout_seconds"]) as resp:
        return json.loads(resp.read().decode("utf-8"))


def read_recorded(cfg: dict | None = None) -> dict:
    cfg = cfg or assumptions.load()
    with open(assumptions.root_path(cfg["weather"]["recorded_file"]), encoding="utf-8") as f:
        return json.load(f)


def get_payload(lat: float, lon: float, cfg: dict | None = None, live=fetch_live, recorded=read_recorded):
    """Return (payload, source) where source is "live" or "recorded". Any failure of the live call
    (no network, timeout, bad answer) falls back to the recorded file."""
    try:
        payload = live(lat, lon, cfg)
        if not (payload.get("hourly") or {}).get("time"):
            raise ValueError("answer has no hourly data")
        return payload, "live"
    except Exception as exc:            # deliberate: any failure means "use the recorded file"
        payload = recorded(cfg)
        payload = dict(payload)
        payload["_fallback_reason"] = "%s: %s" % (type(exc).__name__, exc)
        return payload, "recorded"
