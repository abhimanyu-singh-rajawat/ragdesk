"""FastAPI app: chat (streamed), document library, uploads. Serves the web UI from /web."""
import base64
import io
import json
import os
import secrets
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from . import sources as source_store
from .config import ROOT, settings
from .extract import ocr_available, ocr_image
from .index import embed, index
from .ingest import jobs, save_uploads, start_job, start_url_job
from .llm import build_messages, ping, stream_chat

app = FastAPI(title="Ragdesk", version=__version__)
WEB = ROOT / "web"
MAX_UPLOAD_MB = 200


def auth(x_app_password: Optional[str] = Header(default=None)):
    if settings.app_password and not secrets.compare_digest(x_app_password or "", settings.app_password):
        raise HTTPException(401, "password required")


# ---------------------------------------------------------------- status
@app.get("/api/status")
def status(_=Depends(auth)):
    settings.reload()
    ok, err = ping()
    return {"version": __version__,
            "llm": {"model": settings.llm_model, "online": ok, "error": err, "vision": settings.llm_vision},
            "ocr": ocr_available(), "app": {"name": settings.app_name, "tagline": settings.app_tagline}, "index": index.stats(), "password": bool(settings.app_password)}


@app.get("/api/auth")
def auth_check(_=Depends(auth)):
    return {"ok": True}


# ---------------------------------------------------------------- library
@app.get("/api/documents")
def documents(_=Depends(auth)):
    return {"collections": index.collections(), "documents": index.documents(),
            "jobs": [j for j in jobs.values() if j["status"] != "done" or j.get("errors")][-5:]}


@app.post("/api/documents")
async def upload(files: List[UploadFile] = File(...), collection: str = Form("General"), _=Depends(auth)):
    payload, total = [], 0
    for f in files:
        data = await f.read()
        total += len(data)
        if total > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"upload larger than {MAX_UPLOAD_MB} MB; split it or use the Kaggle notebook")
        payload.append((f.filename, data))
    collection, paths = save_uploads(payload, collection)
    if not paths:
        raise HTTPException(400, "no supported files (pdf, docx, pptx, ppt, txt, md, images, zip)")
    return start_job(collection, paths)


class SourceRequest(BaseModel):
    url: str
    collection: str = "General"
    max_pages: int = 300


@app.get("/api/sources")
def list_sources(_=Depends(auth)):
    return {"sources": source_store.list_sources()}


@app.post("/api/sources")
def add_source(req: SourceRequest, _=Depends(auth)):
    url = req.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(400, "enter a full URL, e.g. https://docs.example.com")
    max_pages = max(1, min(req.max_pages or 300, 2000))
    return start_url_job(req.collection, url, max_pages)


@app.post("/api/sources/{sid}/sync")
def sync_source(sid: str, _=Depends(auth)):
    rec = source_store.get(sid)
    if not rec:
        raise HTTPException(404, "source not found")
    return start_url_job(rec["collection"], rec["start_url"], rec["max_pages"])


@app.delete("/api/sources/{sid}")
def delete_source(sid: str, _=Depends(auth)):
    source_store.remove(sid)
    return {"removed": True}


@app.get("/api/jobs/{jid}")
def job(jid: str, _=Depends(auth)):
    if jid not in jobs:
        raise HTTPException(404)
    return jobs[jid]


@app.delete("/api/documents")
def delete(file: str = Query(...), _=Depends(auth)):
    removed = index.remove_file(file)
    p = (settings.docs_dir / file).resolve()
    if p.is_file() and settings.docs_dir.resolve() in p.parents:
        p.unlink()
    return {"removed_chunks": removed}


# ---------------------------------------------------------------- chat
class Turn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    question: str = ""
    collection: str = "All"
    length: str = "medium"
    history: List[Turn] = []
    image: Optional[str] = None      # data URL (data:image/png;base64,...)


def _sse(obj):
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


@app.post("/api/chat")
def chat(req: ChatRequest, _=Depends(auth)):
    settings.reload()
    def gen():
        image_text = ""
        if req.image:
            try:
                from PIL import Image
                raw = base64.b64decode(req.image.split(",", 1)[-1])
                image_text = ocr_image(Image.open(io.BytesIO(raw)))
                yield _sse({"type": "image_text", "text": image_text,
                            "note": None if image_text or settings.llm_vision else "no text could be read from the image"})
            except Exception as e:
                yield _sse({"type": "image_text", "text": "", "note": f"could not read image: {e}"})
        query = " ".join(x for x in (req.question.strip(), image_text) if x)
        if not query:
            yield _sse({"type": "error", "message": "Type a question or attach an image with readable text."})
            return
        hits = index.search(embed([query])[0], settings.top_k, req.collection) if index.chunks else []
        yield _sse({"type": "sources", "sources": [
            {"n": i + 1, "collection": c["collection"], "folder": c.get("folder", ""), "file": c["file"],
             "name": Path(c["file"]).name, "page": c.get("page", 1), "method": c.get("method", "text"),
             "score": round(s, 3), "text": c["text"][:700]} for i, (c, s) in enumerate(hits)]})
        msgs = build_messages(req.question, hits, req.length, [t.model_dump() for t in req.history],
                              req.image, image_text)
        try:
            for delta in stream_chat(msgs):
                yield _sse({"type": "token", "text": delta})
            yield _sse({"type": "done"})
        except Exception as e:
            yield _sse({"type": "error", "message": f"LLM not reachable: {e}"})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- settings
EDITABLE = {  # .env key -> type
    "LLM_BASE_URL": str, "LLM_API_KEY": str, "LLM_MODEL": str, "LLM_VISION": bool,
    "LLM_TEMPERATURE": float, "LLM_MAX_TOKENS": int, "LLM_EXTRA_BODY": str,
    "TOP_K": int, "SYSTEM_PROMPT": str, "APP_NAME": str, "APP_TAGLINE": str,
}


def _current():
    s = settings
    return {"LLM_BASE_URL": s.llm_base_url, "LLM_API_KEY": "", "has_api_key": bool(s.llm_api_key),
            "LLM_MODEL": s.llm_model, "LLM_VISION": s.llm_vision, "LLM_TEMPERATURE": s.llm_temperature,
            "LLM_MAX_TOKENS": s.llm_max_tokens,
            "LLM_EXTRA_BODY": json.dumps(s.llm_extra_body) if s.llm_extra_body else "",
            "TOP_K": s.top_k, "SYSTEM_PROMPT": s.system_prompt, "APP_NAME": s.app_name, "APP_TAGLINE": s.app_tagline}


@app.get("/api/settings")
def get_settings(_=Depends(auth)):
    settings.reload()
    return _current()


def _quote(v: str) -> str:
    if v == "" or all(c.isalnum() or c in "-_./:@+" for c in v):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


@app.put("/api/settings")
def put_settings(body: dict, _=Depends(auth)):
    updates = {}
    for k, v in body.items():
        if k not in EDITABLE or v is None:
            continue
        if k == "LLM_API_KEY" and v == "":
            continue                       # empty = keep the stored key
        typ = EDITABLE[k]
        try:
            v = ("true" if v else "false") if typ is bool else str(typ(v)).strip()
        except (TypeError, ValueError):
            raise HTTPException(400, f"invalid value for {k}")
        if k == "LLM_EXTRA_BODY" and v:
            try:
                json.loads(v)
            except json.JSONDecodeError:
                raise HTTPException(400, "Extra request body must be valid JSON")
        updates[k] = v
    if body.get("clear_api_key"):
        updates["LLM_API_KEY"] = ""
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in updates and not line.lstrip().startswith("#"):
            lines[i] = f"{key}={_quote(updates[key])}"
            seen.add(key)
    lines += [f"{k}={_quote(v)}" for k, v in updates.items() if k not in seen]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for k, v in updates.items():
        os.environ[k] = v
    settings.reload()
    return _current()


@app.get("/api/models")
def list_models(_=Depends(auth)):
    """Models offered by the configured endpoint (for the settings dropdown)."""
    import requests
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    try:
        r = requests.get(settings.llm_base_url + "/models", headers=headers, timeout=8)
        r.raise_for_status()
        return {"models": sorted(m["id"] for m in r.json().get("data", []))}
    except Exception as e:
        return {"models": [], "error": str(e)[:200]}


# ---------------------------------------------------------------- web UI
@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB), name="web")


def main():
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
