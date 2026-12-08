"""LAYER 2 entry points, called from ObjectScript (Rush.API, Rush.Task.IngestHumidity) and from scripts.
Builds one Service per process. Has run on a GitHub runner (see FIRST-RUN-UNKNOWNS.md U11, U12)."""
from __future__ import annotations

import json
import os
import threading

from core.settings import load_settings

from . import assumptions

_lock = threading.Lock()
_service = None


def _file_values(cfg) -> dict:
    p = cfg["paths"]["settings_file"]
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def get_service():
    global _service
    with _lock:
        if _service is None:
            from .iris_backend import IrisBackend
            from .service import Service
            cfg = assumptions.load()
            settings = load_settings(os.environ, _file_values(cfg))
            svc = Service(IrisBackend(cfg), settings, warehouse_uid=cfg["weather"]["warehouse_location_uid"])
            svc.hooks = {"ingest": lambda q: ingest(svc, q), "load": lambda q: load(svc, q),
                         "discover": lambda q: discover(svc, q), "cube": lambda q: build_cube()}
            from . import sco_http
            svc.kpi_source = lambda basis: sco_http.product_kpi(basis, cfg)
            _service = svc
        return _service


def handle(method: str, path: str, query_json: str = "{}") -> str:
    """Return {"status": int, "body": object} as JSON text."""
    return get_service().dispatch_json(method, path, query_json)


def ingest(svc=None, q=None) -> dict:
    from . import humidity_job
    svc = svc or get_service()
    lat, lon, uid = svc.warehouse_point()
    out = humidity_job.run(svc.be, svc.settings, lat, lon, uid, assumptions.load())
    svc.be.drop_cache()
    return out


def load(svc=None, q=None) -> dict:
    from . import setup_load
    svc = svc or get_service()
    out = setup_load.run(assumptions.load(), only=(q or {}).get("table") or None)
    svc.be.drop_cache()
    return out


def discover(svc=None, q=None) -> dict:
    from . import discover as d
    return d.run(assumptions.load())


def run_ingest_json() -> str:
    """Used by the scheduled task and `iris session` one-liners: returns the report as JSON text."""
    return json.dumps(ingest(), default=str)


def build_cube() -> dict:
    """Build the BI cube (Rush.Util.BuildCube) after the data is loaded. Returns the status text."""
    import iris
    st = iris.cls("Rush.Util").BuildCube()
    return {"status": str(st), "ok": st == 1}
