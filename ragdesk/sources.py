"""Persisted record of website sources, so they can be re-synced later."""
import json
import threading
import time
import uuid

from .config import settings

_lock = threading.Lock()


def _path():
    return settings.data_dir / "sources.json"


def _load():
    p = _path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(items):
    _path().write_text(json.dumps(items, indent=2), encoding="utf-8")


def list_sources():
    with _lock:
        return _load()


def upsert(collection, start_url, max_pages):
    """Reuse an existing record for the same (collection, start_url), else create one."""
    with _lock:
        items = _load()
        for s in items:
            if s["collection"] == collection and s["start_url"] == start_url:
                s["max_pages"] = max_pages
                _save(items)
                return s
        rec = {"id": uuid.uuid4().hex[:12], "collection": collection, "start_url": start_url,
               "max_pages": max_pages, "last_synced": None, "pages": 0, "status": "new"}
        items.append(rec)
        _save(items)
        return rec


def update(sid, **fields):
    with _lock:
        items = _load()
        for s in items:
            if s["id"] == sid:
                s.update(fields)
                _save(items)
                return s
        return None


def mark_synced(sid, pages):
    update(sid, last_synced=time.time(), pages=pages, status="synced")


def remove(sid):
    with _lock:
        items = [s for s in _load() if s["id"] != sid]
        _save(items)


def get(sid):
    return next((s for s in _load() if s["id"] == sid), None)
