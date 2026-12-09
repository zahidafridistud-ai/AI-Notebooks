"""SQLite persistence: notebooks, sources, chat messages and generated Studio artifacts."""
import json
import shutil
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS notebooks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nb_id INTEGER NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
  name TEXT, kind TEXT, origin TEXT, pages TEXT,
  active INTEGER DEFAULT 1, indexed INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nb_id INTEGER NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
  role TEXT, content TEXT, refs TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS artifacts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nb_id INTEGER NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
  kind TEXT, title TEXT, data TEXT, files TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
"""


@contextmanager
def conn():
    c = sqlite3.connect(config.DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    config.ensure_dirs()
    with conn() as c:
        c.executescript(SCHEMA)


# ---------- notebooks ----------
def list_notebooks():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM notebooks ORDER BY id")]


def create_notebook(name):
    with conn() as c:
        return c.execute("INSERT INTO notebooks(name) VALUES(?)", (name.strip() or "Untitled notebook",)).lastrowid


def rename_notebook(nb_id, name):
    with conn() as c:
        c.execute("UPDATE notebooks SET name=? WHERE id=?", (name.strip() or "Untitled notebook", nb_id))


def delete_notebook(nb_id):
    with conn() as c:
        c.execute("DELETE FROM notebooks WHERE id=?", (nb_id,))
    shutil.rmtree(config.INDEX_DIR / str(nb_id), ignore_errors=True)
    shutil.rmtree(config.FILES_DIR / str(nb_id), ignore_errors=True)


# ---------- sources ----------
def add_source(nb_id, name, kind, origin, pages):
    with conn() as c:
        return c.execute(
            "INSERT INTO sources(nb_id,name,kind,origin,pages) VALUES(?,?,?,?,?)",
            (nb_id, name, kind, origin, json.dumps(pages))).lastrowid


def list_sources(nb_id, with_pages=False):
    cols = "*" if with_pages else "id,nb_id,name,kind,origin,active,indexed,created"
    with conn() as c:
        rows = [dict(r) for r in c.execute(f"SELECT {cols} FROM sources WHERE nb_id=? ORDER BY id", (nb_id,))]
    if with_pages:
        for r in rows:
            r["pages"] = json.loads(r["pages"] or "[]")
    return rows


def update_source(sid, name, text):
    """Used for editing notes."""
    with conn() as c:
        c.execute("UPDATE sources SET name=?, pages=?, indexed=0 WHERE id=?",
                  (name, json.dumps([{"page": 1, "text": text}]), sid))


def set_active(sid, active):
    with conn() as c:
        c.execute("UPDATE sources SET active=? WHERE id=?", (int(active), sid))


def mark_indexed(ids):
    with conn() as c:
        c.executemany("UPDATE sources SET indexed=1 WHERE id=?", [(i,) for i in ids])


def delete_source(sid):
    with conn() as c:
        c.execute("DELETE FROM sources WHERE id=?", (sid,))


def corpus(nb_id, max_chars=None):
    """All active sources as one string with page markers (used for summaries and Studio)."""
    max_chars = max_chars or config.MAX_CORPUS_CHARS
    srcs = [s for s in list_sources(nb_id, True) if s["active"]]
    if not srcs:
        return ""
    budget = max_chars // len(srcs)
    parts = []
    for s in srcs:
        body = "".join(f"\n[page {p['page']}]\n{p['text']}" for p in s["pages"])
        parts.append(f"=== SOURCE: {s['name']} ==={body[:budget]}")
    return "\n\n".join(parts)


# ---------- messages ----------
def add_message(nb_id, role, content, refs=None):
    with conn() as c:
        c.execute("INSERT INTO messages(nb_id,role,content,refs) VALUES(?,?,?,?)",
                  (nb_id, role, content, json.dumps(refs or [])))


def get_messages(nb_id):
    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM messages WHERE nb_id=? ORDER BY id", (nb_id,))]
    for r in rows:
        r["refs"] = json.loads(r["refs"] or "[]")
    return rows


def clear_messages(nb_id):
    with conn() as c:
        c.execute("DELETE FROM messages WHERE nb_id=?", (nb_id,))


# ---------- studio artifacts ----------
def save_artifact(nb_id, kind, title, data, files=None):
    files = files or {}
    with conn() as c:
        aid = c.execute("INSERT INTO artifacts(nb_id,kind,title,data,files) VALUES(?,?,?,?,?)",
                        (nb_id, kind, title, json.dumps(data), json.dumps(list(files)))).lastrowid
    d = config.FILES_DIR / str(nb_id) / str(aid)
    d.mkdir(parents=True, exist_ok=True)
    for name, blob in files.items():
        (d / name).write_bytes(blob)
    return aid


def list_artifacts(nb_id, kind=None):
    q, args = "SELECT * FROM artifacts WHERE nb_id=?", [nb_id]
    if kind:
        q, args = q + " AND kind=?", args + [kind]
    with conn() as c:
        rows = [dict(r) for r in c.execute(q + " ORDER BY id DESC", args)]
    for r in rows:
        r["data"] = json.loads(r["data"])
        r["files"] = json.loads(r["files"])
    return rows


def read_file(art, name):
    p = config.FILES_DIR / str(art["nb_id"]) / str(art["id"]) / name
    return p.read_bytes() if p.exists() else b""


def delete_artifact(art):
    with conn() as c:
        c.execute("DELETE FROM artifacts WHERE id=?", (art["id"],))
    shutil.rmtree(config.FILES_DIR / str(art["nb_id"]) / str(art["id"]), ignore_errors=True)
