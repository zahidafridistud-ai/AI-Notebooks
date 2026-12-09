"""LangChain + FAISS retrieval, one persistent index per notebook."""
import shutil

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from . import config, db


class GeminiEmbeddings(Embeddings):
    def __init__(self, llm):
        self.llm = llm

    def embed_documents(self, texts):
        return self.llm.embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text):
        return self.llm.embed([text], "RETRIEVAL_QUERY")[0]


def _path(nb_id):
    return str(config.INDEX_DIR / str(nb_id))


def _load(nb_id, emb):
    from langchain_community.vectorstores import FAISS
    p = config.INDEX_DIR / str(nb_id)
    if (p / "index.faiss").exists():
        return FAISS.load_local(str(p), emb, allow_dangerous_deserialization=True)  # our own files
    return None


def ensure_index(nb_id, llm):
    """Embed every source not yet indexed. Safe to call repeatedly."""
    from langchain_community.vectorstores import FAISS
    todo = [s for s in db.list_sources(nb_id, True) if not s["indexed"]]
    if not todo:
        return
    emb = GeminiEmbeddings(llm)
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    docs, ids = [], []
    for s in todo:
        for p in s["pages"]:
            for j, chunk in enumerate(splitter.split_text(p["text"])):
                docs.append(Document(page_content=chunk, metadata={
                    "source_id": s["id"], "source": s["name"], "page": p["page"]}))
                ids.append(f"{s['id']}:{p['page']}:{j}")
    if docs:
        vs = _load(nb_id, emb)
        if vs is None:
            vs = FAISS.from_documents(docs, emb, ids=ids)
        else:
            vs.add_documents(docs, ids=ids)
        vs.save_local(_path(nb_id))
    db.mark_indexed([s["id"] for s in todo])


def remove_source(nb_id, source_id, llm):
    vs = _load(nb_id, GeminiEmbeddings(llm))
    if vs is None:
        return
    ids = [i for i, d in vs.docstore._dict.items() if d.metadata.get("source_id") == source_id]
    if ids:
        if len(ids) >= len(vs.docstore._dict):
            shutil.rmtree(_path(nb_id), ignore_errors=True)
            return
        vs.delete(ids)
        vs.save_local(_path(nb_id))


def reindex_source(nb_id, source_id, llm):
    remove_source(nb_id, source_id, llm)


def retrieve(nb_id, query, llm, k=8):
    active = {s["id"] for s in db.list_sources(nb_id) if s["active"]}
    vs = _load(nb_id, GeminiEmbeddings(llm))
    if vs is None or not active:
        return []
    return vs.similarity_search(query, k=k, fetch_k=max(60, k * 6),
                                filter=lambda m: m.get("source_id") in active)
