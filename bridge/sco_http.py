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


def get_json(path: str, cfg=None, opener=None):
    cfg = cfg or assumptions.load()
    status, text = _request("GET", cfg["web_base_url"].rstrip("/") + path, None, cfg, opener)
    return status, text
