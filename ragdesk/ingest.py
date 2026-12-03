"""Background ingestion jobs: uploaded files -> pages -> chunks -> vectors -> index."""
import threading
import time
import uuid
import zipfile
from pathlib import Path

from . import sources as source_store
from .config import settings
from .crawl import crawl
from .extract import SUPPORTED, chunk_text, extract
from .index import embed, index

jobs = {}
_queue_lock = threading.Lock()   # one ingest at a time (OCR + embedding are heavy)


def _safe_name(name):
    keep = "".join(ch if ch.isalnum() or ch in " ._-()" else "_" for ch in name).strip()
    return keep or "file"


def save_uploads(files, collection):
    """files: list of (filename, bytes). Zips are expanded, keeping their folder structure."""
    collection = _safe_name(collection or "General")
    root = settings.docs_dir / collection
    saved = []
    for name, data in files:
        name = Path(name).name
        if name.lower().endswith(".zip"):
            tmp = root / ("_upload_" + uuid.uuid4().hex + ".zip")
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            with zipfile.ZipFile(tmp) as zf:
                for m in zf.infolist():
                    if m.is_dir() or "__MACOSX" in m.filename:
                        continue
                    parts = [_safe_name(p) for p in Path(m.filename).parts if p not in ("..", "")]
                    if not parts or Path(parts[-1]).suffix.lower() not in SUPPORTED:
                        continue
                    dest = root.joinpath(*parts)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(m))
                    saved.append(dest)
            tmp.unlink()
        elif Path(name).suffix.lower() in SUPPORTED:
            dest = root / _safe_name(name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            saved.append(dest)
    return collection, saved


def start_job(collection, paths):
    jid = uuid.uuid4().hex[:12]
    jobs[jid] = {"id": jid, "collection": collection, "total": len(paths), "done": 0,
                 "current": "", "status": "queued", "added_chunks": 0, "errors": [], "started": time.time()}
    threading.Thread(target=_run, args=(jid, collection, paths), daemon=True).start()
    return jobs[jid]


def _index_file(p: Path, collection, job):
    rel = p.relative_to(settings.docs_dir).as_posix()      # collection/.../file
    parts = Path(rel).parts
    folder = parts[1] if len(parts) > 2 else ""
    job["current"] = p.name
    try:
        recs = []
        for page, text, method in extract(p):
            for j, c in enumerate(chunk_text(text)):
                recs.append({"id": f"{rel}#p{page}#c{j}", "collection": collection, "folder": folder,
                             "file": rel, "page": page, "method": method, "text": c})
        if recs:
            vecs = embed([r["text"] for r in recs])
            index.remove_file(rel)          # re-upload replaces the old version
            index.add(recs, vecs)
            job["added_chunks"] += len(recs)
        else:
            job["errors"].append({"file": p.name, "error": "no text found"})
    except Exception as e:  # keep going on bad files
        job["errors"].append({"file": p.name, "error": f"{type(e).__name__}: {e}"})


def _run(jid, collection, paths):
    job = jobs[jid]
    with _queue_lock:
        job["status"] = "running"
        for p in paths:
            _index_file(p, collection, job)
            job["done"] += 1
        job["status"] = "done"
        job["current"] = ""


def start_url_job(collection, start_url, max_pages=300):
    collection = _safe_name(collection or "General")
    rec = source_store.upsert(collection, start_url, max_pages)
    jid = uuid.uuid4().hex[:12]
    jobs[jid] = {"id": jid, "collection": collection, "total": 0, "done": 0, "current": "Crawling…",
                 "status": "queued", "added_chunks": 0, "errors": [], "started": time.time(),
                 "phase": "crawl", "source_id": rec["id"]}
    threading.Thread(target=_run_url, args=(jid, collection, start_url, max_pages, rec["id"]), daemon=True).start()
    return jobs[jid]


def _run_url(jid, collection, start_url, max_pages, source_id):
    job = jobs[jid]
    with _queue_lock:
        job["status"] = "running"

        def progress(fetched, queued, current):
            job["done"], job["total"], job["current"] = fetched, fetched + queued, current

        root = settings.docs_dir / collection
        root.mkdir(parents=True, exist_ok=True)
        saved, crawl_errors = crawl(start_url, root, max_pages=max_pages, on_progress=progress)
        job["errors"].extend({"file": e["url"], "error": e["error"]} for e in crawl_errors)

        job["phase"] = "index"
        job["total"], job["done"] = len(saved), 0
        for _url, path, _title in saved:
            _index_file(path, collection, job)
            job["done"] += 1

        source_store.mark_synced(source_id, len(saved))
        job["status"] = "done"
        job["current"] = ""
