"""A small on-disk vector index: chunks.jsonl + embeddings.npy (+ meta.json).

The same format is produced by notebooks/kaggle_ingest.ipynb, so a bulk GPU ingest on
Kaggle can be dropped straight into INDEX_DIR.
"""
import json
import threading
from collections import defaultdict
from pathlib import Path

import numpy as np

from .config import settings

_embedder = None
_embed_lock = threading.Lock()


def embedder():
    global _embedder
    with _embed_lock:
        if _embedder is None:
            from sentence_transformers import SentenceTransformer
            dev = settings.embed_device
            if dev == "auto":
                import torch
                dev = "cuda" if torch.cuda.is_available() else "cpu"
            _embedder = SentenceTransformer(settings.embed_model, device=dev)
            if dev == "cuda":
                _embedder.half()
            _embedder.max_seq_length = min(1024, _embedder.max_seq_length or 512)
        return _embedder


def embed(texts, batch_size=16):
    return embedder().encode(list(texts), batch_size=batch_size, normalize_embeddings=True,
                             convert_to_numpy=True, show_progress_bar=False).astype(np.float32)


def _normalize(c):
    """Accept older records that used sem/subject instead of collection/folder."""
    c.setdefault("collection", c.pop("sem", "") or "General")
    c.setdefault("folder", c.pop("subject", "") or "")
    c.setdefault("method", "text")
    return c


class Index:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.chunks, self.emb = [], np.zeros((0, 0), np.float32)
        self.load()

    # ---------- persistence
    def load(self):
        with self.lock:
            cf, ef = self.path / "chunks.jsonl", self.path / "embeddings.npy"
            if cf.exists() and ef.exists():
                self.chunks = [_normalize(json.loads(l)) for l in open(cf, encoding="utf-8") if l.strip()]
                self.emb = np.load(ef).astype(np.float32)
                if len(self.chunks) != len(self.emb):
                    raise RuntimeError(f"index mismatch: {len(self.chunks)} chunks vs {len(self.emb)} vectors")
            else:
                self.chunks, self.emb = [], np.zeros((0, 0), np.float32)
            meta = self.path / "meta.json"
            self.meta = json.loads(meta.read_text()) if meta.exists() else {}

    def save(self):
        with self.lock:
            self.path.mkdir(parents=True, exist_ok=True)
            tmp_c, tmp_e = self.path / "chunks.jsonl.tmp", self.path / "embeddings.tmp.npy"
            with open(tmp_c, "w", encoding="utf-8") as f:
                for c in self.chunks:
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
            np.save(tmp_e, self.emb)
            tmp_c.replace(self.path / "chunks.jsonl")
            tmp_e.replace(self.path / "embeddings.npy")
            self.meta = {"model": settings.embed_model, "dim": int(self.emb.shape[1]) if self.emb.size else 0,
                         "count": len(self.chunks), "normalized": True}
            (self.path / "meta.json").write_text(json.dumps(self.meta, indent=2))

    # ---------- edits
    def add(self, chunks, vectors):
        with self.lock:
            vectors = np.asarray(vectors, np.float32)
            self.emb = vectors if not self.emb.size else np.vstack([self.emb, vectors])
            self.chunks.extend(chunks)
            self.save()

    def remove_file(self, file):
        with self.lock:
            keep = [i for i, c in enumerate(self.chunks) if c["file"] != file]
            removed = len(self.chunks) - len(keep)
            if removed:
                self.chunks = [self.chunks[i] for i in keep]
                self.emb = self.emb[keep] if keep else np.zeros((0, 0), np.float32)
                self.save()
            return removed

    def has_file(self, file):
        return any(c["file"] == file for c in self.chunks)

    # ---------- queries
    def search(self, qvec, k=8, collection=None):
        with self.lock:
            if not self.chunks:
                return []
            scores = self.emb @ qvec
            if collection and collection != "All":
                mask = np.fromiter((c["collection"] == collection for c in self.chunks), bool, len(self.chunks))
                scores = np.where(mask, scores, -1.0)
            idx = np.argsort(-scores)[:k]
            return [(self.chunks[i], float(scores[i])) for i in idx if scores[i] > 0]

    def documents(self):
        with self.lock:
            docs = defaultdict(lambda: {"chunks": 0, "pages": set(), "ocr": 0})
            for c in self.chunks:
                d = docs[(c["collection"], c["file"])]
                d["chunks"] += 1
                d["pages"].add(c.get("page", 1))
                d["ocr"] += c.get("method") == "ocr"
                d["folder"] = c.get("folder", "")
            return [{"collection": col, "file": f, "name": Path(f).name, "folder": d["folder"],
                     "chunks": d["chunks"], "pages": len(d["pages"]), "ocr_chunks": d["ocr"]}
                    for (col, f), d in sorted(docs.items())]

    def collections(self):
        with self.lock:
            return sorted({c["collection"] for c in self.chunks})

    def stats(self):
        with self.lock:
            return {"chunks": len(self.chunks), "documents": len({c["file"] for c in self.chunks}),
                    "collections": self.collections(), "embed_model": self.meta.get("model", settings.embed_model)}


index = Index(settings.index_dir)
