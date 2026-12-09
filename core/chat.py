"""Chat logic: grounded Q&A with page references, summaries, notes and simple explanations."""
from . import db, rag

SYSTEM = """You are AI Notebook, a careful study assistant.
Use ONLY the provided source material. If the answer is not in the sources, say so clearly.
After every factual statement cite its origin like [Source name, p.3].
{style}"""

SIMPLE = "Explain in very simple English: short sentences, everyday words, define any hard term, use small examples."
NORMAL = "Be clear and well organised. Use Markdown (headings, bullet points) when it helps."


def _refs(docs):
    seen, out = set(), []
    for d in docs:
        key = (d.metadata["source"], d.metadata["page"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"source": d.metadata["source"], "page": d.metadata["page"], "snippet": d.page_content[:260]})
    return out


def _condense(llm, question, history):
    if not history:
        return question
    convo = "\n".join(f"{m['role']}: {m['content'][:400]}" for m in history[-6:])
    try:
        return llm.generate(f"Rewrite the final question so it is fully self-contained, using the conversation. "
                            f"Return only the question.\n\n{convo}\nuser: {question}", task="condense").strip() or question
    except Exception:  # noqa
        return question


def ask(llm, nb_id, question, simple=False, mode="qa"):
    """mode: qa | summary | notes | explain. Returns (answer, refs). Raises LLMError."""
    history = [m for m in db.get_messages(nb_id)][-8:]
    style = SIMPLE if simple or mode == "explain" else NORMAL
    system = SYSTEM.format(style=style)
    hist = [{"role": m["role"], "content": m["content"]} for m in history]
    if mode in ("summary", "notes", "explain"):
        corpus = db.corpus(nb_id, 300_000)
        if not corpus:
            return "Add at least one source first.", []
        task = {"summary": "Write a concise summary with a short overview and key points.",
                "notes": "Write detailed, well-structured study notes with headings, bullets, definitions and key facts.",
                "explain": "Explain every main topic of the sources one by one."}[mode]
        ans = llm.generate(f"{task}\n\nUser request: {question}\n\nSOURCES:\n{corpus}", system=system, task=mode)
        return ans, []
    rag.ensure_index(nb_id, llm)
    docs = rag.retrieve(nb_id, _condense(llm, question, history), llm)
    if not docs:
        return "I couldn't find anything in your active sources. Add or enable a source first.", []
    context = "\n\n".join(f"[{d.metadata['source']}, p.{d.metadata['page']}]\n{d.page_content}" for d in docs)
    ans = llm.generate(f"EXCERPTS:\n{context}\n\nQUESTION: {question}", system=system, history=hist, task="chat")
    return ans, _refs(docs)
