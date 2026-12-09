"""Turn PDFs, Word files, text files and web pages into [{page, text}] lists."""
import io
import ipaddress
import re
import socket
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from . import config

UA = {"User-Agent": "Mozilla/5.0 (AI-Notebook source fetcher)"}
MAX_WEB_BYTES = 10 * 1024 * 1024


class IngestError(Exception):
    pass


def paginate(text, size=3000):
    """Split plain text into pseudo-pages (for formats with no real pages)."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pages, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) > size:
            pages.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + p
    if cur:
        pages.append(cur)
    return [{"page": i + 1, "text": t} for i, t in enumerate(pages)]


def parse_pdf(data):
    import pymupdf
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise IngestError(f"Could not open PDF: {e}")
    pages = []
    for i, page in enumerate(doc):
        t = page.get_text("text").strip()
        if t:
            pages.append({"page": i + 1, "text": t})
    if not pages:
        raise IngestError("No selectable text found (scanned PDF?). Run OCR first.")
    return pages


def parse_docx(data):
    import docx
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as e:
        raise IngestError(f"Could not open Word file: {e}")
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    if not parts:
        raise IngestError("The Word file contains no text.")
    return paginate("\n\n".join(parts))


def parse_text(data):
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        raise IngestError("The text file is empty.")
    return paginate(text)


def parse_file(name, data):
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise IngestError(f"{name} is larger than {config.MAX_UPLOAD_MB} MB.")
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        return "pdf", parse_pdf(data)
    if ext == "docx":
        return "docx", parse_docx(data)
    if ext in ("txt", "md"):
        return "text", parse_text(data)
    raise IngestError(f"Unsupported file type: .{ext}")


def _check_public(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise IngestError("Please enter a valid http(s) link.")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror:
        raise IngestError(f"Cannot resolve {p.hostname}.")
    for info in infos:   # block SSRF to internal networks
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise IngestError("Links to private/internal addresses are not allowed.")


def fetch_url(url):
    """Download a web page (or PDF) safely and return an item dict."""
    url = url.strip()
    if not re.match(r"^https?://", url):
        url = "https://" + url
    resp = None
    for _ in range(5):
        _check_public(url)
        try:
            resp = requests.get(url, headers=UA, timeout=20, stream=True, allow_redirects=False)
        except requests.RequestException as e:
            raise IngestError(f"Could not fetch {url}: {e}")
        if resp.is_redirect and resp.headers.get("location"):
            url = requests.compat.urljoin(url, resp.headers["location"])
            continue
        break
    if resp is None or resp.status_code >= 400:
        raise IngestError(f"Website returned an error ({getattr(resp, 'status_code', '?')}).")
    data = resp.raw.read(MAX_WEB_BYTES + 1, decode_content=True)
    if len(data) > MAX_WEB_BYTES:
        raise IngestError("Page is too large.")
    ctype = resp.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        return {"name": url.rsplit("/", 1)[-1] or url, "kind": "pdf", "origin": url, "pages": parse_pdf(data)}
    soup = BeautifulSoup(data, "html.parser")
    title = (soup.title.string.strip() if soup.title and soup.title.string else url)[:120]
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg"]):
        tag.decompose()
    text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
    if len(text) < 200:
        raise IngestError("Could not extract readable text from this page.")
    return {"name": title, "kind": "web", "origin": url, "pages": paginate(text)}
