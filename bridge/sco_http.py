"""Calls to the product's own REST API (through its web gateway). Layer 2: these paths and field names are
guesses kept in config/product_assumptions.json (FIRST-RUN-UNKNOWNS U9, U10).

Uses the standard library only. The product answers 406 when an Accept header is sent to some paths,
so none is sent unless the config says so.
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

from . import assumptions


class ScoError(Exception):
    def __init__(self, status, text):
        super().__init__("HTTP %s: %s" % (status, text[:300]))
        self.status, self.text = status, text


def _request(method, url, body, cfg, opener=None, timeout=30):
    cred = cfg["credentials"]
    headers = {"Authorization": "Basic " + base64.b64encode(("%s:%s" % (cred["user"], cred["password"])).encode()).decode()}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if cfg["issue"].get("send_accept_header"):
        headers["Accept"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
            return r.status, text
    except urllib.error.HTTPError as e:
        raise ScoError(e.code, e.read().decode("utf-8", "replace"))
    except urllib.error.URLError as e:
        raise ScoError(0, str(e.reason))


def issue_payload(window, location_uid, description, severity, cfg=None) -> dict:
    cfg = cfg or assumptions.load()
    f, c = cfg["issue"]["fields"], cfg["issue"]["constants"]
    return {
        f["uid"]: cfg["issue"]["uid_prefix"] + window.key,
        f["description"]: description,
        f["severity"]: severity,
        f["status"]: c["status"],
        f["trigger_type"]: c["trigger_type"],
        f["trigger_object_id"]: c["trigger_object_id"],
        f["impacted_object_type"]: c["impacted_object_type"],
        f["impacted_object_id"]: location_uid,
    }


def post_issue(payload: dict, cfg=None, opener=None) -> dict:
    cfg = cfg or assumptions.load()
    url = cfg["web_base_url"].rstrip("/") + cfg["issue"]["post_path"]
    status, text = _request("POST", url, payload, cfg, opener)
    try:
        body = json.loads(text) if text.strip() else {}
    except ValueError:
        body = {"raw": text[:200]}
    return {"status": status, "body": body}


def get_json(path: str, cfg=None, opener=None, timeout=30):
    cfg = cfg or assumptions.load()
    status, text = _request("GET", cfg["web_base_url"].rstrip("/") + path, None, cfg, opener, timeout)
    return status, text


def _entry(e):
    d = (e or {}).get("details") or {}
    return {"value": e.get("value"), "raw": d.get("rawValue"), "base": d.get("baseValue")}


def product_kpi(basis: str, cfg=None, opener=None):
    """The product's own on-time KPI for one basis, read live: {name, value, raw, base, by_supplier:[{name, value, raw, base}]}.
    Returns None when the product does not answer in time or the answer has another shape. Never raises.
    The product rounds the value up to a whole number (seen on the product, FIRST-RUN-UNKNOWNS.md U8)."""
    cfg = cfg or assumptions.load()
    kpi = cfg["kpi"]
    name = kpi["names"].get(basis)
    if not name:
        return None
    path = kpi["values_path"].replace("{name}", name)
    t = kpi.get("read_timeout_seconds", 3)
    try:
        st, text = get_json(path, cfg, opener, t)
        st2, text2 = get_json(path + "?expandDimension=supplier", cfg, opener, t)
        if st != 200 or st2 != 200:
            return None
        one = json.loads(text)["values"][0]
        rows = [dict(_entry(e), name=str(e["label"])) for e in json.loads(text2)["values"]]
        top = _entry(one)
        return {"name": name, "value": top["value"], "raw": top["raw"], "base": top["base"],
                "by_supplier": [{"name": r["name"], "value": r["value"], "raw": r["raw"], "base": r["base"]} for r in rows]}
    except Exception:  # noqa: BLE001 - a missing proof line must never break the supplier panel
        return None
