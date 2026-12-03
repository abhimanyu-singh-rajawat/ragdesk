"""Crawl a documentation site into markdown files under docs_dir, for the normal ingest pipeline."""
import re
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

UA = "RagdeskBot/1.0 (+https://github.com/abhimanyu-singh-rajawat/ragdesk)"
SKIP_EXT = {".pdf", ".zip", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".js", ".ico", ".woff", ".woff2"}
STRIP_TAGS = ["script", "style", "nav", "footer", "header", "aside", "noscript", "form", "button"]


def _robots(start_url):
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(urljoin(start_url, "/robots.txt"))
    try:
        rp.read()
    except Exception:
        rp = None
    return rp


def _allowed(rp, url):
    if rp is None:
        return True
    try:
        return rp.can_fetch(UA, url)
    except Exception:
        return True


def _same_scope(url, origin, prefix):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or p.netloc != origin:
        return False
    if Path(p.path).suffix.lower() in SKIP_EXT:
        return False
    return p.path.startswith(prefix) or p.path + "/" == prefix


def _html_to_markdown(soup):
    main = soup.find("main") or soup.find("article") or soup.body or soup
    for t in main.find_all(STRIP_TAGS):
        t.decompose()
    lines = []
    for node in main.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "td"]):
        text = node.get_text(" ", strip=True)
        if not text:
            continue
        if node.name and node.name[0] == "h" and node.name[1:].isdigit():
            lines.append("\n" + "#" * int(node.name[1]) + " " + text)
        elif node.name == "li":
            lines.append("- " + text)
        elif node.name == "pre":
            lines.append("\n```\n" + text + "\n```")
        else:
            lines.append(text)
    return "\n\n".join(lines).strip()


def _slug(path, used):
    parts = [re.sub(r"[^a-zA-Z0-9_-]+", "-", p).strip("-") for p in path.strip("/").split("/") if p]
    base = "-".join(parts) or "index"
    name = base
    i = 2
    while name in used:
        name = f"{base}-{i}"
        i += 1
    used.add(name)
    return name + ".md"


def crawl(start_url, dest_dir: Path, max_pages=300, delay=0.25, timeout=15, on_progress=None):
    """BFS-crawl pages under start_url's path prefix on the same host.

    Writes one .md file per page into dest_dir (flat) and returns
    [(url, Path, title)] for pages saved, plus a list of {url, error} failures.
    """
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    try:
        start_url = sess.get(start_url, timeout=timeout, allow_redirects=True).url
    except Exception:
        pass
    origin_parts = urlparse(start_url)
    origin = origin_parts.netloc
    prefix = origin_parts.path or "/"
    if not prefix.endswith("/"):
        last = prefix.rsplit("/", 1)[-1]
        prefix = prefix.rsplit("/", 1)[0] + "/" if "." in last else prefix + "/"
    rp = _robots(start_url)

    seen = {start_url}
    queue = [start_url]
    saved, errors, used_names = [], [], set()

    while queue and len(saved) < max_pages:
        url = queue.pop(0)
        if not _allowed(rp, url):
            continue
        if on_progress:
            on_progress(fetched=len(saved), queued=len(queue), current=url)
        try:
            r = sess.get(url, timeout=timeout)
            r.raise_for_status()
            ctype = r.headers.get("content-type", "")
            if "html" not in ctype:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            errors.append({"url": url, "error": f"{type(e).__name__}: {e}"})
            time.sleep(delay)
            continue

        title = (soup.title.string or url).strip() if soup.title and soup.title.string else url
        body = _html_to_markdown(soup)
        if body:
            name = _slug(urlparse(url).path, used_names)
            dest = dest_dir / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(f"# {title}\n\nSource: {url}\n\n{body}", encoding="utf-8")
            saved.append((url, dest, title))

        for a in soup.find_all("a", href=True):
            nxt, _ = urldefrag(urljoin(url, a["href"]))
            nxt = nxt.rstrip("/")
            if nxt not in seen and _same_scope(nxt, origin, prefix):
                seen.add(nxt)
                queue.append(nxt)
        time.sleep(delay)

    return saved, errors
